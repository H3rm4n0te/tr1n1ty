//! The line format.
//!
//! One sample per line:
//!
//! ```text
//! <timestamp> <series> <value>
//! 1700000000 http.requests{host=web-1,code=200} 17
//! ```
//!
//! - Leading and trailing whitespace (spaces, tabs, `\r`) is ignored. An empty line, or a
//!   line whose first non-whitespace character is `#`, is skipped (it is not a record).
//! - Fields are separated by one or more spaces or tabs. A record has exactly 3 fields,
//!   otherwise the error is `FieldCount(<number of fields>)`.
//! - `timestamp` and `value` are integer literals: an optional `-` followed by one or more
//!   ASCII digits, and the number must fit in an `i64`. Nothing else is accepted (no `+`,
//!   no spaces, no `_`). Errors: `BadTimestamp(field)` / `BadValue(field)`.
//! - `series` is `metric` or `metric{tags}` (see [`parse_series`]).
//! - Fields are checked left to right; the error is about the first bad field.
//!
//! The same series may appear many times; samples with the same series and timestamp are
//! summed by the store (they are counter increments).

use crate::error::ParseError;
use crate::key::SeriesKey;

/// One parsed sample.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Record {
    pub ts: i64,
    pub key: SeriesKey,
    pub value: i64,
}

/// Parses one line. Returns `Ok(None)` for a blank or comment line.
pub fn parse_line(line: &str) -> Result<Option<Record>, ParseError> {
    let line = line.trim();
    if line.is_empty() || line.starts_with('#') {
        return Ok(None);
    }
    let fields: Vec<&str> = line.split_whitespace().collect();
    if fields.len() != 3 {
        return Err(ParseError::FieldCount(fields.len()));
    }
    let ts = parse_int(fields[0]).ok_or_else(|| ParseError::BadTimestamp(fields[0].to_string()))?;
    let key = parse_series(fields[1])?;
    let value = parse_int(fields[2]).ok_or_else(|| ParseError::BadValue(fields[2].to_string()))?;
    Ok(Some(Record { ts, key, value }))
}

/// `-?[0-9]+` that fits in an i64 (`str::parse` alone would also accept a leading `+`).
pub(crate) fn parse_int(s: &str) -> Option<i64> {
    let digits = s.strip_prefix('-').unwrap_or(s);
    if digits.is_empty() || !digits.bytes().all(|b| b.is_ascii_digit()) {
        return None;
    }
    s.parse().ok()
}

pub(crate) fn is_name(s: &str) -> bool {
    let mut chars = s.chars();
    match chars.next() {
        Some(c) if c.is_ascii_lowercase() || c == '_' => {}
        _ => return false,
    }
    s.len() <= 64 && chars.all(|c| c.is_ascii_lowercase() || c.is_ascii_digit() || c == '_' || c == '.')
}

pub(crate) fn is_tag_value(s: &str) -> bool {
    !s.is_empty() && s.chars().all(|c| c.is_ascii_alphanumeric() || c == '_' || c == '.' || c == '-')
}

/// Parses a series: `metric` or `metric{key=value,...}`.
///
/// - `metric` and tag keys: 1 to 64 characters; the first is `a-z` or `_`, the others
///   `a-z`, `0-9`, `_` or `.`. Otherwise `BadMetric(metric)` (for the metric) or
///   `BadTag(tag)` (for a key).
/// - tag values: one or more of `A-Z a-z 0-9 _ . -`. Otherwise `BadTag(tag)`.
/// - Tags are separated by `,`; each is `key=value`. `{}` means no tags. A tag without
///   `=`, an empty tag (`{a=1,}`), or a missing closing `}` (or text after it) is
///   `BadTag(..)`. A key that appears twice is `DuplicateTag(key)`.
pub fn parse_series(s: &str) -> Result<SeriesKey, ParseError> {
    let (metric, rest) = match s.find('{') {
        Some(i) => (&s[..i], Some(&s[i + 1..])),
        None => (s, None),
    };
    if !is_name(metric) {
        return Err(ParseError::BadMetric(metric.to_string()));
    }
    let mut tags = Vec::new();
    if let Some(rest) = rest {
        let body = match rest.strip_suffix('}') {
            Some(b) if !b.contains('}') && !b.contains('{') => b,
            _ => return Err(ParseError::BadTag(rest.to_string())),
        };
        if !body.is_empty() {
            for tag in body.split(',') {
                let (k, v) = tag.split_once('=').ok_or_else(|| ParseError::BadTag(tag.to_string()))?;
                if !is_name(k) || !is_tag_value(v) {
                    return Err(ParseError::BadTag(tag.to_string()));
                }
                if tags.iter().any(|(existing, _): &(String, String)| existing == k) {
                    return Err(ParseError::DuplicateTag(k.to_string()));
                }
                tags.push((k.to_string(), v.to_string()));
            }
        }
    }
    Ok(SeriesKey::new(metric, tags))
}
