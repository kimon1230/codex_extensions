# Language checks

Use the sections that match the changed paths and supported runtimes. Check existing safeguards before proposing a regression test.

## Python

- For mutable defaults, trace writes across two calls that omit the argument. Check whether a copy isolates each caller or the API promises shared state.
- If parsing fails midstream, check that the context manager releases owned handles and leaves borrowed streams usable.

## JavaScript and TypeScript

- For an asynchronous save, follow a rejected promise through the caller's error handler. Check that failure preserves edits and a successful retry clears the error.
- Where external data enters typed code, compare a valid response with a missing field. Check which runtime guard or schema narrows the value before use.

## Go

- If a consumer returns early, follow context cancellation through blocked producers. Look for a test that observes worker exit.
- For buffered output, check whether a flush error reaches the caller before success is reported.

## Rust

- Trace ownership of a lock guard through early returns. Check that another request can acquire the lock after an error.
- If a caller distinguishes missing data from failed reads, verify that error conversion preserves both outcomes.

## Java

- Where a service borrows a database connection, trace cleanup on exceptions. Check that the pool's active count returns to its prior value after a failed request.

## Shell and PowerShell

- For shell pipelines, trace an upstream failure under the supported interpreter. Check the reported status and whether partial output replaces valid data.
- Where PowerShell handles native tools, check how a nonzero exit reaches the caller. Compare success and failure paths before cleanup changes the status.
