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
    let mut reader = RecordReader::new(chunk.as_bytes());
    for item in reader.by_ref() {
        match item {
            Ok(rec) => {
                stats.records += 1;
                store.insert(rec)?;
            }
            Err(e) => return Err(Error::Parse { chunk: index, line: e.line, error: e.error }),
        }
    }
    stats.skipped = reader.lines_read() as u64 - stats.records;
    Ok((store, stats))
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
        for (i, chunk) in chunks.iter().enumerate() {
            let (s, st) = ingest_chunk(i, chunk)?;
            store.merge(s)?;
            stats.records += st.records;
            stats.skipped += st.skipped;
        }
        return Ok((store, stats));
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
            let before = stats.lock().unwrap().clone();
            let result = ingest_chunk(i, &chunk).and_then(|(local, st)| {
                store.lock().unwrap().merge(local)?;
                Ok(st)
            });
            match result {
                Ok(st) => {
                    *stats.lock().unwrap() = Stats {
                        records: before.records + st.records,
                        skipped: before.skipped + st.skipped,
                    };
                }
                Err(e) => {
                    let mut failure = failure.lock().unwrap();
                    if failure.is_none() {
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
