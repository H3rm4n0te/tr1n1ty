use std::sync::atomic::{AtomicUsize, Ordering};
use std::sync::{Arc, Mutex};
use std::thread;
use std::time::Duration;

use pulse::*;

/// Deterministic pseudo-random data: `n` lines over a few series, with comments and blanks.
fn chunk(seed: u64, n: usize) -> String {
    let mut x = seed.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407);
    let mut out = String::new();
    for i in 0..n {
        x = x.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407);
        let r = (x >> 33) as i64;
        match i % 17 {
            0 => out.push_str("# comment\n"),
            8 => out.push('\n'),
            _ => out.push_str(&format!(
                "{} req{{host=h{},code={}}} {}\n",
                r % 500 - 100,
                r % 7,
                200 + (r % 3) * 100,
                r % 1000 - 300
            )),
        }
    }
    out
}

#[test]
fn pool_join_returns_after_all_jobs() {
    for size in [0usize, 1, 3, 8] {
        let pool = Pool::new(size);
        let done = Arc::new(AtomicUsize::new(0));
        for i in 0..50 {
            let done = Arc::clone(&done);
            pool.execute(move || {
                if i % 10 == 0 {
                    thread::sleep(Duration::from_millis(20));
                }
                done.fetch_add(1, Ordering::SeqCst);
            });
        }
        pool.join();
        assert_eq!(done.load(Ordering::SeqCst), 50, "size {size}");
    }
    // An idle pool joins too.
    Pool::new(4).join();
    // Jobs may run concurrently: 4 jobs that wait for each other finish on 4 workers.
    let pool = Pool::new(4);
    let gate = Arc::new((Mutex::new(0usize), std::sync::Condvar::new()));
    for _ in 0..4 {
        let gate = Arc::clone(&gate);
        pool.execute(move || {
            let (m, cv) = &*gate;
            let mut n = m.lock().unwrap();
            *n += 1;
            cv.notify_all();
            while *n < 4 {
                n = cv.wait(n).unwrap();
            }
        });
    }
    pool.join();
}

#[test]
fn parallel_matches_sequential() {
    let chunks: Vec<String> = (0..48).map(|i| chunk(i, 1500 + (i as usize * 37) % 400)).collect();
    let (seq_store, seq_stats) = ingest_parallel(chunks.clone(), 1).unwrap();
    assert!(seq_stats.records > 60_000);
    for round in 0..3 {
        for workers in [2usize, 4, 8] {
            let (store, stats) = ingest_parallel(chunks.clone(), workers).unwrap();
            assert_eq!(stats, seq_stats, "stats, {workers} workers, round {round}");
            assert!(store == seq_store, "store differs, {workers} workers, round {round}");
        }
    }
    let (store, stats) = ingest_parallel(Vec::new(), 4).unwrap();
    assert_eq!((store.len(), stats), (0, Stats::default()));
    let (_, stats) = ingest_parallel(chunks[..2].to_vec(), 16).unwrap();
    let (_, seq2) = ingest_parallel(chunks[..2].to_vec(), 0).unwrap();
    assert_eq!(stats, seq2);
}

#[test]
fn parallel_reports_first_error() {
    for round in 0..3 {
        let mut chunks: Vec<String> = (0..40).map(|i| chunk(100 + i, 300)).collect();
        // Chunk 3 is big and fails on its last line; chunks 25 and 30 fail on early lines.
        let mut big = chunk(7, 60_000);
        big.push_str("1 cpu\n");
        chunks[3] = big;
        chunks[25] = format!("1 a 1\n2 b\n{}", chunks[25]);
        chunks[30] = format!("1 A 1\n{}", chunks[30]);
        let seq = ingest_parallel(chunks.clone(), 1).unwrap_err();
        assert!(matches!(seq, Error::Parse { chunk: 3, error: ParseError::FieldCount(2), .. }), "{seq:?}");
        for workers in [4usize, 6] {
            let e = ingest_parallel(chunks.clone(), workers).unwrap_err();
            assert_eq!(e, seq, "{workers} workers, round {round}");
        }
        // Without chunk 3's error, chunk 25 line 2 is the first one.
        chunks[3] = chunk(7, 100);
        for workers in [1usize, 5] {
            let e = ingest_parallel(chunks.clone(), workers).unwrap_err();
            assert!(matches!(e, Error::Parse { chunk: 25, error: ParseError::FieldCount(2), .. }), "{workers} workers: {e:?}");
        }
    }
}
