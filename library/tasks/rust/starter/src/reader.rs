//! Streaming reader over any `BufRead`.

use std::io::BufRead;

use crate::error::{LineError, ParseError};
use crate::record::{parse_line, Record};

/// Yields the records of a text in the line format, one at a time.
///
/// - Blank and comment lines are skipped.
/// - A line that does not parse yields `Err(LineError { line, error })`, where `line` is
///   the 1-based number of the physical line in the input (every line counts, including
///   blank and comment lines); reading then continues with the next line.
/// - A read error (I/O error or invalid UTF-8) yields one `Err` with `ParseError::Io`,
///   after which the iterator is finished.
pub struct RecordReader<R> {
    inner: R,
    line: usize,
    buf: String,
    done: bool,
}

impl<R: BufRead> RecordReader<R> {
    pub fn new(inner: R) -> RecordReader<R> {
        RecordReader { inner, line: 0, buf: String::new(), done: false }
    }

    /// Number of lines read so far.
    pub fn lines_read(&self) -> usize {
        self.line
    }
}

impl<R: BufRead> Iterator for RecordReader<R> {
    type Item = Result<Record, LineError>;

    fn next(&mut self) -> Option<Self::Item> {
        while !self.done {
            self.buf.clear();
            match self.inner.read_line(&mut self.buf) {
                Ok(0) => self.done = true,
                Ok(_) => match parse_line(&self.buf) {
                    Ok(None) => continue,
                    Ok(Some(rec)) => {
                        self.line += 1;
                        return Some(Ok(rec));
                    }
                    Err(error) => {
                        self.line += 1;
                        return Some(Err(LineError { line: self.line, error }));
                    }
                },
                Err(e) => {
                    self.done = true;
                    self.line += 1;
                    return Some(Err(LineError { line: self.line, error: ParseError::Io(e.to_string()) }));
                }
            }
        }
        None
    }
}
