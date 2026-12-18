//! `pulse`: a tiny in-memory time-series store for counter samples.
//!
//! Input is a line-oriented text format (see [`record`]). Records are collected in a
//! [`Store`], which can roll a series up into fixed-width time buckets or answer
//! aggregate [`Query`]s. Large inputs can be ingested on several threads with
//! [`ingest_parallel`].

pub mod error;
pub mod key;
pub mod pool;
pub mod query;
pub mod reader;
pub mod record;
pub mod store;

pub use error::{Error, LineError, ParseError};
pub use key::SeriesKey;
pub use pool::{ingest_parallel, Pool, Stats};
pub use query::{Agg, Matcher, Query, QueryError, Row};
pub use reader::RecordReader;
pub use record::{parse_line, parse_series, Record};
pub use store::{Bucket, Store};
