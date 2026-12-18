//! Error types used across the crate.

use std::fmt;

/// Why one line of input could not be parsed.
///
/// The `String` payload is the offending piece of input text: the whole timestamp or
/// value field, the metric name, the offending tag text, or (for `DuplicateTag`) the
/// repeated tag key.
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum ParseError {
    /// The line does not have exactly three fields; the payload is the number found.
    FieldCount(usize),
    /// The timestamp field is not a valid `i64` literal.
    BadTimestamp(String),
    /// The metric name is empty or uses characters that are not allowed.
    BadMetric(String),
    /// A tag is malformed: no `=`, bad key or value, missing `}`, ...
    BadTag(String),
    /// The same tag key appears twice in one series.
    DuplicateTag(String),
    /// The value field is not a valid `i64` literal.
    BadValue(String),
    /// The line could not be read (I/O error or invalid UTF-8).
    Io(String),
}

impl fmt::Display for ParseError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            ParseError::FieldCount(n) => write!(f, "expected 3 fields, found {n}"),
            ParseError::BadTimestamp(s) => write!(f, "bad timestamp '{s}'"),
            ParseError::BadMetric(s) => write!(f, "bad metric '{s}'"),
            ParseError::BadTag(s) => write!(f, "bad tag '{s}'"),
            ParseError::DuplicateTag(s) => write!(f, "duplicate tag '{s}'"),
            ParseError::BadValue(s) => write!(f, "bad value '{s}'"),
            ParseError::Io(s) => write!(f, "read error: {s}"),
        }
    }
}

impl std::error::Error for ParseError {}

/// A [`ParseError`] together with the 1-based line number where it happened.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct LineError {
    pub line: usize,
    pub error: ParseError,
}

impl fmt::Display for LineError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(f, "line {}: {}", self.line, self.error)
    }
}

impl std::error::Error for LineError {}

/// Errors from the store and from ingestion.
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum Error {
    /// Line `line` (1-based) of input chunk `chunk` (0-based) could not be parsed.
    Parse { chunk: usize, line: usize, error: ParseError },
    /// A result does not fit in an `i64`.
    Overflow,
    /// A rollup width that is not positive.
    BadWidth(i64),
}

impl fmt::Display for Error {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Error::Parse { chunk, line, error } => write!(f, "chunk {chunk} line {line}: {error}"),
            Error::Overflow => write!(f, "overflow"),
            Error::BadWidth(w) => write!(f, "width must be positive, got {w}"),
        }
    }
}

impl std::error::Error for Error {}
