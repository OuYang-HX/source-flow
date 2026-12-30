//! Experimental, source-independent backward liveness solver.
//!
//! No FFI types in the solver. Every modeled stop is a public enum variant.
//! An invalid internal graph returns Fault and never becomes an empty solution.
#![deny(unsafe_op_in_unsafe_fn, unreachable_patterns, unused_must_use)]
use std::collections::VecDeque;
use std::panic::catch_unwind;

const MAX_BLOCKS: usize = 512;
const MAX_VARIABLES: usize = 128;
const MAX_WORDS: usize = 2_100_000;
const MAX_WORK: usize = 500_000;
const FIXPOINT: usize = 65_536;
const VERSION: u32 = 1;

#[derive(Debug, PartialEq, Eq)]
enum Unsupported {
    Prerequisite,
    OutsideBlock,
}

#[derive(Debug, PartialEq, Eq)]
enum Budget {
    Size,
    Location,
    Iteration,
}

#[derive(Debug, PartialEq, Eq)]
enum Outcome {
    Solved(Vec<Block>),
    Unsupported(Unsupported),
    Exhausted(Budget),
}

#[derive(Debug, PartialEq, Eq)]
enum Fault {
    Version,
    Readiness,
    Truncated,
    Trailing,
    BlockId,
    InvalidRange,
    OutputSize,
    Buffer,
    Panic,
}

#[derive(Debug, Default, PartialEq, Eq)]
struct Block {
    reads: u128,
    writes: u128,
    input: u128,
    output: u128,
}

#[derive(Debug, PartialEq, Eq)]
struct Span {
    start: u32,
    end: u32,
}

struct Words<'a>(std::slice::Iter<'a, u32>);

impl Words<'_> {
    fn take(&mut self) -> Result<u32, Fault> {
        self.0.next().copied().ok_or(Fault::Truncated)
    }

    fn span(&mut self) -> Result<Span, Fault> {
        let (start, end) = (self.take()?, self.take()?);
        if end < start {
            return Err(Fault::InvalidRange);
        }
        Ok(Span { start, end })
    }
}

struct Graph {
    ids: Vec<(u32, usize)>,
    // Shortest container, then start, end, id, and the original list position.
    ranges: Vec<(u32, u32, u32, u32, usize)>,
    pred: Vec<Vec<usize>>,
    succ: Vec<Vec<usize>>,
}

impl Graph {
    fn new(input: &mut Words<'_>, count: usize) -> Result<Self, Fault> {
        let mut ids = Vec::with_capacity(count);
        let mut ranges = Vec::with_capacity(count);
        for i in 0..count {
            let id = input.take()?;
            let Span { start, end } = input.span()?;
            ids.push((id, i));
            if start < end {
                ranges.push((end - start, start, end, id, i));
            }
        }
        ids.sort_unstable();
        if ids.windows(2).any(|p| p[0].0 == p[1].0) {
            return Err(Fault::BlockId);
        }
        ranges.sort_unstable();
        Ok(Self {
            ids,
            ranges,
            pred: vec![Vec::new(); count],
            succ: vec![Vec::new(); count],
        })
    }

    fn position(&self, id: u32) -> Result<usize, Fault> {
        // Most graphs have dense ordered block ids. Retain arbitrary ids for
        // projection and for the independent graph-level comparison.
        if let Some(&(candidate, i)) = self.ids.get(id as usize) {
            if id == candidate {
                return Ok(i);
            }
        }
        let index = self
            .ids
            .binary_search_by_key(&id, |v| v.0)
            .map_err(|_| Fault::BlockId)?;
        Ok(self.ids[index].1)
    }

    fn edges(&mut self, input: &mut Words<'_>) -> Result<(), Fault> {
        let count = input.take()?;
        for _ in 0..count {
            let a = self.position(input.take()?)?;
            let b = self.position(input.take()?)?;
            self.succ[a].push(b);
        }
        for (a, targets) in self.succ.iter_mut().enumerate() {
            targets.sort_unstable();
            targets.dedup();
            for &b in targets.iter() {
                self.pred[b].push(a);
            }
        }
        Ok(())
    }
}

#[derive(Clone, Copy)]
enum Access {
    Read,
    Write,
}

fn solve(words: &[u32]) -> Result<Outcome, Fault> {
    let mut input = Words(words.iter());
    if input.take()? != VERSION {
        return Err(Fault::Version);
    }
    match input.take()? {
        0 if input.0.len() == 0 => return Ok(Outcome::Unsupported(Unsupported::Prerequisite)),
        0 => return Err(Fault::Trailing),
        1 => {}
        _ => return Err(Fault::Readiness),
    }
    let count = input.take()? as usize;
    let variables = input.take()? as usize;
    if count > MAX_BLOCKS || variables > MAX_VARIABLES {
        // Oversize inputs consist only of the header. No partial graphs.
        if input.0.len() != 0 {
            return Err(Fault::Trailing);
        }
        return Ok(Outcome::Exhausted(Budget::Size));
    }
    let mut graph = Graph::new(&mut input, count)?;
    let mut blocks: Vec<Block> = (0..count).map(|_| Block::default()).collect();
    let mut remaining = MAX_WORK;
    // A semantic stop cannot hide a malformed tail. Continue validation,
    // without doing any more lookup or fixed-point work.
    let mut stopped = None;
    for slot in 0..variables {
        for access in [Access::Read, Access::Write] {
            let events = input.take()?;
            for _ in 0..events {
                let event = input.span()?;
                if stopped.is_some() {
                    continue;
                }
                // Charge the same work as the Python solver, even if the first
                // containing block happens to be found very early.
                let Some(left) = remaining.checked_sub(graph.ranges.len()) else {
                    stopped = Some(Outcome::Exhausted(Budget::Location));
                    continue;
                };
                remaining = left;
                let owner = graph
                    .ranges
                    .iter()
                    .find(|r| r.1 <= event.start && r.2 >= event.end);
                let Some(&(_, _, _, _, i)) = owner else {
                    stopped = Some(Outcome::Unsupported(Unsupported::OutsideBlock));
                    continue;
                };
                match access {
                    Access::Read => blocks[i].reads |= 1u128 << slot,
                    Access::Write => blocks[i].writes |= 1u128 << slot,
                }
            }
        }
    }
    graph.edges(&mut input)?;
    if input.0.next().is_some() {
        return Err(Fault::Trailing);
    }
    Ok(stopped.unwrap_or_else(|| propagate(&graph, blocks, FIXPOINT)))
}

fn propagate(graph: &Graph, mut blocks: Vec<Block>, mut budget: usize) -> Outcome {
    let mut queue: VecDeque<usize> = (0..blocks.len()).rev().collect();
    let mut queued = vec![true; blocks.len()];
    while let Some(i) = queue.pop_front() {
        queued[i] = false;
        let Some(rest) = budget.checked_sub(1 + graph.succ[i].len()) else {
            return Outcome::Exhausted(Budget::Iteration);
        };
        budget = rest;
        let out = graph.succ[i]
            .iter()
            .fold(0, |acc, &j| acc | blocks[j].input);
        let block = &mut blocks[i];
        block.output = out;
        let incoming = block.reads | (out & !block.writes);
        if incoming != block.input {
            block.input = incoming;
            for &p in &graph.pred[i] {
                if !queued[p] {
                    queue.push_back(p);
                    queued[p] = true;
                }
            }
        }
    }
    Outcome::Solved(blocks)
}

// Allocate and decode in the caller. A status never doubles as an empty answer.
fn emit(outcome: Outcome, output: &mut [u8]) -> Result<u64, Fault> {
    match outcome {
        Outcome::Unsupported(reason) => Ok(match reason {
            Unsupported::Prerequisite => 1,
            Unsupported::OutsideBlock => 2,
        }),
        Outcome::Exhausted(limit) => Ok(match limit {
            Budget::Size => 3,
            Budget::Location => 4,
            Budget::Iteration => 5,
        }),
        Outcome::Solved(blocks) => {
            let capacity = output.len();
            let mut dst = output.iter_mut();
            for block in blocks {
                for mut bits in [block.reads, block.writes, block.input, block.output] {
                    *dst.next().ok_or(Fault::OutputSize)? = bits.count_ones() as u8;
                    while bits != 0 {
                        *dst.next().ok_or(Fault::OutputSize)? = bits.trailing_zeros() as u8;
                        bits &= bits - 1;
                    }
                }
            }
            Ok(((capacity - dst.len()) as u64) << 32)
        }
    }
}

fn status(result: Result<u64, Fault>) -> u64 {
    match result {
        Ok(answer) => answer,
        Err(fault) => match fault {
            Fault::Version => 101,
            Fault::Truncated => 102,
            Fault::Trailing => 103,
            Fault::BlockId => 104,
            Fault::InvalidRange => 105,
            Fault::OutputSize => 106,
            Fault::Buffer => 107,
            Fault::Panic => 108,
            Fault::Readiness => 109,
        },
    }
}

/// Invoke the solver from a trusted, same-process benchmark adapter.
///
/// # Safety
/// The two buffers must be aligned, non-overlapping, valid for their declared
/// lengths and kept alive for this entire call. No other thread may write either
/// buffer or read the output concurrently. The lengths count u32s and bytes
/// respectively. A nonzero low word is a stop or fault, never a solution.
/// On success the high word counts initialized output bytes.
#[no_mangle]
pub unsafe extern "C" fn source_flow_v2(
    words: *const u32,
    length: usize,
    output: *mut u8,
    capacity: usize,
) -> u64 {
    if words.is_null()
        || output.is_null()
        || !words.is_aligned()
        || length > MAX_WORDS
        || capacity > MAX_BLOCKS * 4 * (MAX_VARIABLES + 1)
    {
        return status(Err(Fault::Buffer));
    }
    let result = catch_unwind(|| {
        // SAFETY: only borrowed for the call under the adapter contract above.
        let input = unsafe { std::slice::from_raw_parts(words, length) };
        let answer = solve(input)?;
        // SAFETY: output points at the adapter's fresh, exclusive allocation.
        let dst = unsafe { std::slice::from_raw_parts_mut(output, capacity) };
        emit(answer, dst)
    });
    status(result.unwrap_or(Err(Fault::Panic)))
}

#[cfg(test)]
mod tests {
    use super::*;

    fn fixture() -> Vec<u32> {
        // A read on only one arm remains live before the branch. Non-dense ids.
        vec![
            1, 1, 4, 1, 8, 0, 0, 7, 2, 5, 6, 6, 9, 5, 10, 10, 1, 6, 7, 1, 2, 3, 5, 8, 7, 8, 6, 7,
            5, 6, 5, 6, 5,
        ]
    }

    #[test]
    fn live_branch() {
        let outcome = solve(&fixture()).unwrap();
        let Outcome::Solved(rows) = outcome else {
            panic!("expected a solved graph")
        };
        assert_eq!((rows[0].input, rows[0].output), (1, 1));
        assert_eq!((rows[1].reads, rows[1].writes, rows[1].input), (0, 1, 0));
        assert_eq!((rows[2].reads, rows[2].writes, rows[2].input), (1, 0, 1));
        assert_eq!(rows[3], Block::default());
    }

    #[test]
    fn graph_and_policy_stops_are_distinct() {
        assert_eq!(
            solve(&[1, 0]),
            Ok(Outcome::Unsupported(Unsupported::Prerequisite))
        );
        assert_eq!(solve(&[1, 1, 513, 0]), Ok(Outcome::Exhausted(Budget::Size)));
        assert_eq!(solve(&[1, 1, 1, 129]), Ok(Outcome::Exhausted(Budget::Size)));
        assert_eq!(
            solve(&[1, 1, 0, 1, 1, 8, 9, 0, 0]),
            Ok(Outcome::Unsupported(Unsupported::OutsideBlock))
        );
        let mut words = vec![1, 1, 512, 1];
        for i in 0..512 {
            words.extend([i, 0, 2]);
        }
        words.push(1000);
        words.extend([0, 1].repeat(1000));
        words.extend([0, 0]);
        assert_eq!(solve(&words), Ok(Outcome::Exhausted(Budget::Location)));
        let graph = Graph::new(&mut Words([0, 0, 0].iter()), 1).unwrap();
        assert_eq!(
            propagate(&graph, vec![Block::default()], 0),
            Outcome::Exhausted(Budget::Iteration)
        );
    }

    #[test]
    fn malformed_never_becomes_unknown() {
        let mut data = fixture();
        for i in 0..data.len() {
            assert_eq!(solve(&data[..i]), Err(Fault::Truncated));
        }
        data.push(7);
        assert_eq!(solve(&data), Err(Fault::Trailing));
        assert_eq!(solve(&[0]), Err(Fault::Version));
        assert_eq!(solve(&[1, 1, 1, 0, 0, 2, 1]), Err(Fault::InvalidRange));
        assert_eq!(solve(&[1, 1, 2, 0, 0, 0, 1, 0, 2, 3]), Err(Fault::BlockId));
        assert_eq!(solve(&[1, 1, 1, 0, 0, 1, 2, 1, 0, 2]), Err(Fault::BlockId));
    }

    #[test]
    fn malformed_precedes_unsupported_or_exhausted() {
        assert_eq!(solve(&[1, 0, 7]), Err(Fault::Trailing));
        assert_eq!(solve(&[1, 2, 0, 0, 0]), Err(Fault::Readiness));
        assert_eq!(solve(&[1, 1, 0, 1, 1, 8, 9]), Err(Fault::Truncated));
        assert_eq!(
            solve(&[1, 1, 0, 1, 1, 8, 9, 0, 1, 0, 1]),
            Err(Fault::BlockId)
        );
        assert_eq!(solve(&[1, 1, 513, 2, 99]), Err(Fault::Trailing));
    }

    #[test]
    fn returned_length_ignores_unused_capacity() {
        let mut output = [0xff; 256];
        let count = emit(solve(&fixture()).unwrap(), &mut output).unwrap();
        assert_eq!(count & 0xffff_ffff, 0);
        let used = (count >> 32) as usize;
        assert_eq!(used, 21);
        assert_eq!(&output[used..], &[0xff; 235]);
    }

    #[test]
    fn complete_empty_has_an_explicit_success_status() {
        let mut out = [0; 4];
        assert_eq!(
            emit(solve(&[1, 1, 1, 0, 0, 0, 0, 0]).unwrap(), &mut out),
            Ok(4u64 << 32)
        );
        assert_eq!(out, [0; 4]);
        assert_eq!(
            emit(solve(&fixture()).unwrap(), &mut out),
            Err(Fault::OutputSize)
        );
        assert_eq!(status(Err(Fault::Panic)), 108);
    }

    #[test]
    fn all_stops_have_separate_codes() {
        let mut codes = vec![0];
        for stop in [
            Outcome::Unsupported(Unsupported::Prerequisite),
            Outcome::Unsupported(Unsupported::OutsideBlock),
            Outcome::Exhausted(Budget::Size),
            Outcome::Exhausted(Budget::Location),
            Outcome::Exhausted(Budget::Iteration),
        ] {
            codes.push(status(emit(stop, &mut [])));
        }
        for fault in [
            Fault::Version,
            Fault::Truncated,
            Fault::Trailing,
            Fault::BlockId,
            Fault::InvalidRange,
            Fault::OutputSize,
            Fault::Buffer,
            Fault::Panic,
            Fault::Readiness,
        ] {
            codes.push(status(Err(fault)));
        }
        assert_eq!(
            codes,
            [0, 1, 2, 3, 4, 5, 101, 102, 103, 104, 105, 106, 107, 108, 109]
        );
    }
}
