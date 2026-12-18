//! A small worker pool and parallel ingestion.

use std::sync::mpsc::{self, Receiver, Sender};
use std::sync::{Arc, Mutex};
use std::thread::{self, JoinHandle};

use crate::error::Error;
use crate::reader::RecordReader;
use crate::store::Store;

type Job = Box<dyn FnOnce() + Send + 'static>;

/// A fixed set of worker threads that run submitted jobs.
pub struct Pool {
    tx: Option<Sender<Job>>,
    workers: Vec<JoinHandle<()>>,
}

impl Pool {
    /// Starts `size` worker threads (`size` 0 is treated as 1).
    pub fn new(size: usize) -> Pool {
        let (tx, rx) = mpsc::channel::<Job>();
        let rx: Arc<Mutex<Receiver<Job>>> = Arc::new(Mutex::new(rx));
        let workers = (0..size.max(1))
            .map(|_| {
                let rx = Arc::clone(&rx);
                thread::spawn(move || loop {
                    let job = rx.lock().unwrap().recv();
                    match job {
                        Ok(job) => job(),
                        Err(_) => break,
                    }
                })
            })
            .collect();
        Pool { tx: Some(tx), workers }
    }

    /// Queues a job. Jobs start in submission order, on whichever worker is free.
    pub fn execute<F: FnOnce() + Send + 'static>(&self, f: F) {
        if let Some(tx) = &self.tx {
            tx.send(Box::new(f)).expect("pool workers are gone");
        }
    }

    /// Waits until every queued job has finished, then stops the worker threads.
    pub fn join(mut self) {
        // Closing the channel lets each worker's recv() fail once the queue is empty.
        drop(self.tx.take());
        for worker in self.workers.drain(..) {
            worker.join().unwrap();
        }
    }
}

/// Counts from an ingestion run.
#[derive(Debug, Default, Clone, PartialEq, Eq)]
pub struct Stats {
    /// Records parsed (blank and comment lines are not records).
    pub records: u64,
    /// Blank and comment lines.
    pub skipped: u64,
}

/// Parses one chunk into its own store.
fn ingest_chunk(index: usize, chunk: &str) -> Result<(Store, Stats), Error> {
    let mut store = Store::new();
    let mut stats = Stats::default();
    let mut overflow = false;
    let mut reader = RecordReader::new(chunk.as_bytes());
    for item in reader.by_ref() {
        match item {
            Ok(rec) => {
                stats.records += 1;
                overflow |= store.insert(rec).is_err();
            }
            Err(e) => return Err(Error::Parse { chunk: index, line: e.line, error: e.error }),
        }
    }
    if overflow {
        return Err(Error::Overflow);
    }
    stats.skipped = reader.lines_read() as u64 - stats.records;
    Ok((store, stats))
}

/// Parse errors beat overflow; among parse errors the lowest (chunk, line) wins.
fn precedes(a: &Error, b: &Error) -> bool {
    match (a, b) {
        (Error::Parse { chunk: c1, line: l1, .. }, Error::Parse { chunk: c2, line: l2, .. }) => (c1, l1) < (c2, l2),
        (Error::Parse { .. }, _) => true,
        _ => false,
    }
}

/// Ingests several chunks of text (each in the line format; line numbers start at 1 in
/// every chunk) using `workers` threads (0 is treated as 1).
///
/// The result is exactly what ingesting the chunks one after another, in order, gives:
/// the same `Store` and the same `Stats`, whatever the number of workers. If any line
/// fails to parse, the error is the one sequential ingestion would report: the first bad
/// line of the lowest-numbered chunk that has one. If a sum overflows (and no line fails
/// to parse), the result is `Err(Error::Overflow)`.
pub fn ingest_parallel(chunks: Vec<String>, workers: usize) -> Result<(Store, Stats), Error> {
    if workers <= 1 {
        let mut store = Store::new();
        let mut stats = Stats::default();
        let mut overflow = false;
        for (i, chunk) in chunks.iter().enumerate() {
            match ingest_chunk(i, chunk) {
                Ok((s, st)) => {
                    overflow |= store.merge(s).is_err();
                    stats.records += st.records;
                    stats.skipped += st.skipped;
                }
                Err(e @ Error::Parse { .. }) => return Err(e),
                Err(_) => overflow = true,
            }
        }
        return if overflow { Err(Error::Overflow) } else { Ok((store, stats)) };
    }

    let store = Arc::new(Mutex::new(Store::new()));
    let stats = Arc::new(Mutex::new(Stats::default()));
    let failure: Arc<Mutex<Option<Error>>> = Arc::new(Mutex::new(None));
    let pool = Pool::new(workers);
    for (i, chunk) in chunks.into_iter().enumerate() {
        let store = Arc::clone(&store);
        let stats = Arc::clone(&stats);
        let failure = Arc::clone(&failure);
        pool.execute(move || {
            let result = ingest_chunk(i, &chunk).and_then(|(local, st)| {
                store.lock().unwrap().merge(local)?;
                Ok(st)
            });
            match result {
                Ok(st) => {
                    let mut stats = stats.lock().unwrap();
                    stats.records += st.records;
                    stats.skipped += st.skipped;
                }
                Err(e) => {
                    let mut failure = failure.lock().unwrap();
                    if failure.as_ref().map_or(true, |old| precedes(&e, old)) {
                        *failure = Some(e);
                    }
                }
            }
        });
    }
    pool.join();

    if let Some(e) = failure.lock().unwrap().take() {
        return Err(e);
    }
    let store = Arc::try_unwrap(store).expect("jobs finished").into_inner().unwrap();
    let stats = Arc::try_unwrap(stats).expect("jobs finished").into_inner().unwrap();
    Ok((store, stats))
}
