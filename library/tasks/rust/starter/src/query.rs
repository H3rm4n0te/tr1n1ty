//! Aggregate queries over a [`Store`]. NOT IMPLEMENTED YET: see TASK.md for the spec.

use std::fmt;
use std::str::FromStr;

use crate::store::Store;

/// The aggregate function of a query.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Agg {
    Sum,
    Count,
    Min,
    Max,
}

/// A tag condition on the selected series.
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum Matcher {
    /// `key=value`: the series has tag `key` with exactly this value.
    Eq(String, String),
    /// `key!=value`: the series has no tag `key`, or a different value for it.
    Ne(String, String),
}

/// A parsed query, e.g. `sum(http.requests{code!=200}) by (host) range 0..3600`.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Query {
    pub agg: Agg,
    pub metric: String,
    /// In the order written.
    pub matchers: Vec<Matcher>,
    /// Group-by tag keys, in the order written. Empty: one single group.
    pub by: Vec<String>,
    /// `range FROM..TO`: only points with `FROM <= ts < TO`.
    pub range: Option<(i64, i64)>,
}

/// One result row: the group's labels (one `(key, value)` per `by` key, in `by` order,
/// value `""` when the series has no such tag) and the aggregated value.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Row {
    pub labels: Vec<(String, String)>,
    pub value: i64,
}

/// Why a query could not be parsed or evaluated.
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum QueryError {
    /// Malformed query text; the message is free-form.
    Syntax(String),
    /// A name followed by `(` that is not an aggregate function, e.g. `avg`.
    UnknownAgg(String),
    /// `range FROM..TO` with `FROM >= TO`.
    BadRange { from: i64, to: i64 },
    /// A sum does not fit in an `i64`.
    Overflow,
}

impl fmt::Display for QueryError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            QueryError::Syntax(m) => write!(f, "syntax error: {m}"),
            QueryError::UnknownAgg(a) => write!(f, "unknown aggregate '{a}'"),
            QueryError::BadRange { from, to } => write!(f, "empty range {from}..{to}"),
            QueryError::Overflow => write!(f, "overflow"),
        }
    }
}

impl std::error::Error for QueryError {}

impl FromStr for Query {
    type Err = QueryError;

    fn from_str(_s: &str) -> Result<Query, QueryError> {
        todo!("parse queries (see TASK.md)")
    }
}

impl Store {
    /// Evaluates a query (see TASK.md).
    pub fn query(&self, _q: &Query) -> Result<Vec<Row>, QueryError> {
        todo!("evaluate queries (see TASK.md)")
    }
}
