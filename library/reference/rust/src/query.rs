//! Aggregate queries over a [`Store`] (grammar and semantics: see TASK.md).

use std::collections::BTreeMap;
use std::fmt;
use std::str::FromStr;

use crate::key::SeriesKey;
use crate::record::{is_name, is_tag_value};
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

impl Matcher {
    /// Does this condition hold for the series?
    pub fn matches(&self, key: &SeriesKey) -> bool {
        match self {
            Matcher::Eq(k, v) => key.tag(k) == Some(v.as_str()),
            Matcher::Ne(k, v) => key.tag(k) != Some(v.as_str()),
        }
    }
}

/// Hand-written recursive-descent parser over the query text.
struct Parser<'a> {
    s: &'a str,
    i: usize,
}

fn syntax<T>(msg: impl Into<String>) -> Result<T, QueryError> {
    Err(QueryError::Syntax(msg.into()))
}

impl<'a> Parser<'a> {
    fn ws(&mut self) {
        while matches!(self.s.as_bytes().get(self.i), Some(b' ' | b'\t')) {
            self.i += 1;
        }
    }

    /// Skips whitespace, then consumes `tok` if it comes next.
    fn eat(&mut self, tok: &str) -> bool {
        self.ws();
        if self.s[self.i..].starts_with(tok) {
            self.i += tok.len();
            true
        } else {
            false
        }
    }

    fn expect(&mut self, tok: &str) -> Result<(), QueryError> {
        if self.eat(tok) {
            Ok(())
        } else {
            syntax(format!("expected '{tok}' at offset {}", self.i))
        }
    }

    /// Skips whitespace, then takes the longest run of bytes accepted by `ok`.
    fn run(&mut self, ok: impl Fn(u8) -> bool) -> &'a str {
        self.ws();
        let start = self.i;
        while self.s.as_bytes().get(self.i).is_some_and(|&b| ok(b)) {
            self.i += 1;
        }
        &self.s[start..self.i]
    }

    fn word(&mut self) -> &'a str {
        self.run(|b| b.is_ascii_lowercase() || b.is_ascii_digit() || b == b'_' || b == b'.')
    }

    fn name(&mut self, what: &str) -> Result<String, QueryError> {
        let w = self.word();
        if is_name(w) {
            Ok(w.to_string())
        } else {
            syntax(format!("expected {what} at offset {}", self.i))
        }
    }

    fn value(&mut self) -> Result<String, QueryError> {
        let v = self.run(|b| b.is_ascii_alphanumeric() || b == b'_' || b == b'.' || b == b'-');
        if is_tag_value(v) {
            Ok(v.to_string())
        } else {
            syntax(format!("expected tag value at offset {}", self.i))
        }
    }

    fn int(&mut self) -> Result<i64, QueryError> {
        self.ws();
        let start = self.i;
        if self.s.as_bytes().get(self.i) == Some(&b'-') {
            self.i += 1;
        }
        let digits = self.run_digits();
        if digits == 0 {
            return syntax(format!("expected integer at offset {start}"));
        }
        self.s[start..self.i].parse().or_else(|_| syntax(format!("integer out of range at offset {start}")))
    }

    fn run_digits(&mut self) -> usize {
        let start = self.i;
        while self.s.as_bytes().get(self.i).is_some_and(|b| b.is_ascii_digit()) {
            self.i += 1;
        }
        self.i - start
    }

    /// Next word without consuming it.
    fn peek_word(&mut self) -> &'a str {
        let save = self.i;
        let w = self.word();
        self.i = save;
        w
    }

    fn query(&mut self) -> Result<Query, QueryError> {
        let agg_name = self.word();
        self.ws();
        if !self.s[self.i..].starts_with('(') {
            return syntax("expected an aggregate like sum(...)");
        }
        let agg = match agg_name {
            "sum" => Agg::Sum,
            "count" => Agg::Count,
            "min" => Agg::Min,
            "max" => Agg::Max,
            other if is_name(other) => return Err(QueryError::UnknownAgg(other.to_string())),
            _ => return syntax("expected an aggregate like sum(...)"),
        };
        self.expect("(")?;
        let metric = self.name("metric name")?;
        let mut matchers = Vec::new();
        if self.eat("{") && !self.eat("}") {
            loop {
                let key = self.name("tag key")?;
                let ne = if self.eat("!=") {
                    true
                } else if self.eat("=") {
                    false
                } else {
                    return syntax(format!("expected '=' or '!=' at offset {}", self.i));
                };
                let value = self.value()?;
                matchers.push(if ne { Matcher::Ne(key, value) } else { Matcher::Eq(key, value) });
                if self.eat("}") {
                    break;
                }
                self.expect(",")?;
            }
        }
        self.expect(")")?;

        let mut by = Vec::new();
        if self.peek_word() == "by" {
            self.word();
            self.expect("(")?;
            loop {
                let tag = self.name("tag key")?;
                if by.contains(&tag) {
                    return syntax(format!("tag '{tag}' listed twice in by"));
                }
                by.push(tag);
                if self.eat(")") {
                    break;
                }
                self.expect(",")?;
            }
        }

        let mut range = None;
        if self.peek_word() == "range" {
            self.word();
            let from = self.int()?;
            self.expect("..")?;
            let to = self.int()?;
            if from >= to {
                return Err(QueryError::BadRange { from, to });
            }
            range = Some((from, to));
        }

        self.ws();
        if self.i != self.s.len() {
            return syntax(format!("unexpected text at offset {}", self.i));
        }
        Ok(Query { agg, metric, matchers, by, range })
    }
}

impl FromStr for Query {
    type Err = QueryError;

    fn from_str(s: &str) -> Result<Query, QueryError> {
        Parser { s, i: 0 }.query()
    }
}

/// Running aggregate of one group. The sum is kept in i128 so the result does not depend
/// on the order in which points are visited.
struct Acc {
    count: i64,
    sum: i128,
    min: i64,
    max: i64,
}

impl Acc {
    fn new(v: i64) -> Acc {
        Acc { count: 1, sum: v as i128, min: v, max: v }
    }

    fn push(&mut self, v: i64) {
        self.count += 1;
        self.sum += v as i128;
        self.min = self.min.min(v);
        self.max = self.max.max(v);
    }

    fn finish(&self, agg: Agg) -> Result<i64, QueryError> {
        match agg {
            Agg::Sum => i64::try_from(self.sum).map_err(|_| QueryError::Overflow),
            Agg::Count => Ok(self.count),
            Agg::Min => Ok(self.min),
            Agg::Max => Ok(self.max),
        }
    }
}

impl Store {
    /// Evaluates a query (see TASK.md).
    pub fn query(&self, q: &Query) -> Result<Vec<Row>, QueryError> {
        let mut groups: BTreeMap<Vec<&str>, Acc> = BTreeMap::new();
        let selected = self
            .iter()
            .filter(|(key, _)| key.metric() == q.metric && q.matchers.iter().all(|m| m.matches(key)));
        for (key, points) in selected {
            let labels: Vec<&str> = q.by.iter().map(|t| key.tag(t).unwrap_or("")).collect();
            let values = points
                .iter()
                .filter(|(ts, _)| q.range.map_or(true, |(from, to)| from <= **ts && **ts < to))
                .map(|(_, v)| *v);
            for v in values {
                match groups.get_mut(&labels) {
                    Some(acc) => acc.push(v),
                    None => {
                        groups.insert(labels.clone(), Acc::new(v));
                    }
                }
            }
        }
        groups
            .into_iter()
            .map(|(labels, acc)| {
                Ok(Row {
                    labels: q.by.iter().cloned().zip(labels.into_iter().map(String::from)).collect(),
                    value: acc.finish(q.agg)?,
                })
            })
            .collect()
    }
}
