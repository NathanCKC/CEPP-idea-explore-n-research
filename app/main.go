// shop is a deliberately small order system used as a test subject.
//
// One binary, several roles (argv[1]):
//
//	frontend     HTTP entry point, forwards to orders
//	orders       reads/writes Redis (via Sentinel), PostgreSQL, and a payment API
//	payments     fake payment provider
//	backup       one-shot job: dump the orders table to object storage
//	loadgen      constant load; prints one JSON line per request
//
// The application knows nothing about network policy. Every failover path in it
// is an ordinary resilience feature that works when no policy is enforced.
package main

import (
	"bytes"
	"context"
	"encoding/json"
	"fmt"
	"io"
	"log"
	"net/http"
	"os"
	"strconv"
	"strings"
	"time"

	"github.com/jackc/pgx/v5/pgxpool"
	"github.com/minio/minio-go/v7"
	"github.com/minio/minio-go/v7/pkg/credentials"
	"github.com/redis/go-redis/v9"
)

func env(k, def string) string {
	if v := os.Getenv(k); v != "" {
		return v
	}
	return def
}

func main() {
	if len(os.Args) < 2 {
		log.Fatal("usage: shop <frontend|orders|payments|backup|loadgen>")
	}
	switch os.Args[1] {
	case "frontend":
		frontend()
	case "orders":
		orders()
	case "payments":
		payments()
	case "backup":
		backup()
	case "loadgen":
		loadgen()
	default:
		log.Fatalf("unknown role %q", os.Args[1])
	}
}

func serve(mux *http.ServeMux) {
	mux.HandleFunc("/healthz", func(w http.ResponseWriter, _ *http.Request) { w.Write([]byte("ok")) })
	log.Println("listening on :8080")
	log.Fatal(http.ListenAndServe(":8080", mux))
}

// ---------------------------------------------------------------- frontend

func frontend() {
	target := env("ORDERS_URL", "http://orders:8080/order")
	client := &http.Client{Timeout: 6 * time.Second, Transport: &http.Transport{DisableKeepAlives: true}}
	mux := http.NewServeMux()
	mux.HandleFunc("/checkout", func(w http.ResponseWriter, r *http.Request) {
		req, _ := http.NewRequestWithContext(r.Context(), "POST", target, nil)
		resp, err := client.Do(req)
		if err != nil {
			w.WriteHeader(http.StatusBadGateway)
			json.NewEncoder(w).Encode(map[string]string{"orders": err.Error()})
			return
		}
		defer resp.Body.Close()
		w.WriteHeader(resp.StatusCode)
		io.Copy(w, resp.Body)
	})
	serve(mux)
}

// ------------------------------------------------------------------ orders

// result reports each dependency separately so the experiment can tell which
// path failed, not only that the request failed.
type result struct {
	Cart    string `json:"cart"`
	DB      string `json:"db"`
	Payment string `json:"payment"`
}

func orders() {
	// Redis through Sentinel: the standard client-side failover mechanism.
	rdb := redis.NewFailoverClient(&redis.FailoverOptions{
		MasterName:      "cart",
		SentinelAddrs:   strings.Split(env("SENTINELS", "redis-sentinel:26379"), ","),
		DialTimeout:     time.Second,
		ReadTimeout:     time.Second,
		WriteTimeout:    time.Second,
		MaxRetries:      1,
		ConnMaxLifetime: 10 * time.Second,
	})

	// PostgreSQL through the operator's read-write Service.
	cfg, err := pgxpool.ParseConfig(env("DATABASE_URL", ""))
	if err != nil {
		log.Fatal(err)
	}
	cfg.MaxConns = 8
	cfg.MaxConnLifetime = 10 * time.Second // reconnect often, so the learners see the path
	cfg.ConnConfig.ConnectTimeout = time.Second
	pool, err := pgxpool.NewWithConfig(context.Background(), cfg)
	if err != nil {
		log.Fatal(err)
	}
	go func() {
		for {
			_, err := pool.Exec(context.Background(),
				`CREATE TABLE IF NOT EXISTS orders (id bigserial PRIMARY KEY, created timestamptz DEFAULT now())`)
			if err == nil {
				return
			}
			log.Println("schema:", err)
			time.Sleep(2 * time.Second)
		}
	}()

	primary := env("PAYMENTS_URL", "http://payments:8080/charge")
	dr := env("PAYMENTS_DR_URL", "")
	pay := &http.Client{Timeout: 800 * time.Millisecond, Transport: &http.Transport{DisableKeepAlives: true}}
	charge := func(url string) error {
		resp, err := pay.Post(url, "application/json", bytes.NewReader([]byte(`{}`)))
		if err != nil {
			return err
		}
		defer resp.Body.Close()
		if resp.StatusCode != 200 {
			return fmt.Errorf("status %d", resp.StatusCode)
		}
		return nil
	}

	mux := http.NewServeMux()
	mux.HandleFunc("/order", func(w http.ResponseWriter, _ *http.Request) {
		ctx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
		defer cancel()
		res := result{Cart: "ok", DB: "ok", Payment: "primary"}
		failed := false

		cctx, c1 := context.WithTimeout(ctx, 1500*time.Millisecond)
		if err := rdb.Incr(cctx, "cart").Err(); err != nil {
			res.Cart, failed = "FAIL: "+err.Error(), true
		}
		c1()

		dctx, c2 := context.WithTimeout(ctx, 1500*time.Millisecond)
		if _, err := pool.Exec(dctx, `INSERT INTO orders DEFAULT VALUES`); err != nil {
			res.DB, failed = "FAIL: "+err.Error(), true
		}
		c2()

		if err := charge(primary); err != nil {
			if err2 := charge(dr); err2 != nil {
				res.Payment, failed = "FAIL: primary: "+err.Error()+"; dr: "+err2.Error(), true
			} else {
				res.Payment = "dr"
			}
		}

		if failed {
			w.WriteHeader(http.StatusServiceUnavailable)
		}
		json.NewEncoder(w).Encode(res)
	})
	serve(mux)
}

// ---------------------------------------------------------------- payments

func payments() {
	mux := http.NewServeMux()
	mux.HandleFunc("/charge", func(w http.ResponseWriter, _ *http.Request) { w.Write([]byte(`{"charged":true}`)) })
	serve(mux)
}

// ------------------------------------------------------------------ backup

func backup() {
	ctx, cancel := context.WithTimeout(context.Background(), 20*time.Second)
	defer cancel()

	cfg, err := pgxpool.ParseConfig(env("DATABASE_URL", ""))
	if err != nil {
		log.Fatal(err)
	}
	cfg.ConnConfig.ConnectTimeout = 5 * time.Second
	pool, err := pgxpool.NewWithConfig(ctx, cfg)
	if err != nil {
		log.Fatal("BACKUP FAILED (database): ", err)
	}
	conn, err := pool.Acquire(ctx)
	if err != nil {
		log.Fatal("BACKUP FAILED (database): ", err)
	}
	var dump bytes.Buffer
	if _, err := conn.Conn().PgConn().CopyTo(ctx, &dump, `COPY orders TO STDOUT`); err != nil {
		log.Fatal("BACKUP FAILED (database): ", err)
	}
	log.Printf("dumped %d bytes", dump.Len())

	mc, err := minio.New(env("S3_ENDPOINT", "backup-store:9000"), &minio.Options{
		Creds: credentials.NewStaticV4(os.Getenv("S3_ACCESS_KEY"), os.Getenv("S3_SECRET_KEY"), ""),
	})
	if err != nil {
		log.Fatal("BACKUP FAILED (object store): ", err)
	}
	const bucket = "backups"
	ok, err := mc.BucketExists(ctx, bucket)
	if err == nil && !ok {
		err = mc.MakeBucket(ctx, bucket, minio.MakeBucketOptions{})
	}
	if err != nil {
		log.Fatal("BACKUP FAILED (object store): ", err)
	}
	name := "orders-" + time.Now().UTC().Format("20060102T150405") + ".copy"
	if _, err := mc.PutObject(ctx, bucket, name, &dump, int64(dump.Len()), minio.PutObjectOptions{}); err != nil {
		log.Fatal("BACKUP FAILED (object store): ", err)
	}
	log.Println("BACKUP OK", name)
}

// ----------------------------------------------------------------- loadgen

func loadgen() {
	url := env("TARGET", "http://frontend.shop:8080/checkout")
	rps, _ := strconv.Atoi(env("RPS", "4"))
	client := &http.Client{Timeout: 7 * time.Second, Transport: &http.Transport{DisableKeepAlives: true}}
	enc := json.NewEncoder(os.Stdout)
	lines := make(chan map[string]any, 1000)
	go func() {
		for l := range lines {
			enc.Encode(l)
		}
	}()
	for range time.Tick(time.Second / time.Duration(rps)) {
		go func() {
			start := time.Now()
			line := map[string]any{"t": float64(start.UnixMilli()) / 1000}
			resp, err := client.Post(url, "application/json", nil)
			if err != nil {
				line["status"], line["error"] = 0, err.Error()
			} else {
				var r result
				body, _ := io.ReadAll(resp.Body)
				resp.Body.Close()
				json.Unmarshal(body, &r)
				line["status"], line["cart"], line["db"], line["payment"] = resp.StatusCode, r.Cart, r.DB, r.Payment
			}
			line["ms"] = time.Since(start).Milliseconds()
			lines <- line
		}()
	}
}
