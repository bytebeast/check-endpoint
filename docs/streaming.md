# Streaming responses (`-S`)

[Back to README](../README.md)

`-S`/`--stream` times every chunk of the response body as it arrives, not just
the first and last byte, and adds three columns after `PROTO`: `CHUNKS`,
`AVG_GAP` and `MAX_GAP`. Use it on SSE and chunked-transfer endpoints, LLM
chat-completion APIs included, to see whether a response streams smoothly or
stalls mid-transfer. What each column can point at is under
[`[CHUNKS]` `[AVG_GAP]` `[MAX_GAP]`](what-can-it-find.md#chunks-avg_gap-max_gap---streaming-responses-sse--chunked-transfer).

![check-endpoint -S against a chat-completion endpoint](../images/streaming.png)

## Examples

```bash
# Test an SSE / chunked-streaming endpoint and see per-chunk cadence
./check-endpoint.py -c 10 -S -H "Accept: text/event-stream" https://example.com/stream

# Streaming cadence as a distribution: p50/p95/p99 over every inter-chunk gap
./check-endpoint.py -S --stats https://example.com/v1/events

# Stream mode against a real chat-completion endpoint (auth + POST body)
./check-endpoint.py -X POST -d '{"stream": true, "prompt": "hi"}' \
    -H "Content-Type: application/json" -H "Authorization: Bearer xyz123" \
    -S https://api.example.com/v1/chat
```

`-S` only changes how the _response_ is measured. It has no effect on what you
send, so `-X`/`-d`/`-H` work as usual.

## How the columns are measured

Without `-S`, a streaming response is still measured meaningfully: `1ST_BYTE` is
the time until the first chunk/token arrives, and `BODY_DL` is the total
duration of the whole stream. What's missing without `-S` is the rhythm of the
stream, whether it arrives steadily or in bursts with stalls.

`AVG_GAP` and `MAX_GAP` measure the time strictly between chunks. The first
chunk's arrival is deliberately excluded, since that span is already the DNS +
TCP + TLS + PRE-TRANSFER + 1ST_BYTE columns; counting it again here would
misreport ordinary connection setup as if it were an in-stream stall. With fewer
than 2 chunks there's no inter-chunk gap to measure, so both columns correctly
show `n/a` rather than a misleading number.

This makes `AVG_GAP` close to the metric LLM serving benchmarks call
**Inter-Token Latency (ITL)**, the average time between successive tokens.
Measuring it over the wire, rather than trusting server-side logs, captures what
the client actually experiences: network jitter, reverse-proxy buffering, and
load-balancer hops are all included, not just model-side generation time.

One caveat on reading it as literal ITL: a chunk is one libcurl write-callback
invocation - one TCP read - not one token. A buffering proxy, or simply a fast
stream, coalesces several SSE events into a single chunk, which lowers `CHUNKS`
and widens each gap. Add `--stats` and the tool counts SSE frames as it goes, so
it can report both readings separately - see
[Streaming gap percentiles](#streaming-gap-percentiles--s---stats) below.

Note also that `AVG_GAP` is one number per request, which is a weak summary of
something as spiky as a token stream: a response that ticks along at 5ms and
stalls once for 1.2s reports `AVG_GAP 13ms`, a value it never actually
exhibited. `--stats` is what turns that into a distribution.

## Streaming gap percentiles (`-S --stats`)

![check-endpoint -S --stats](../images/streaming-stats.png)

With `-S`, `--stats` prints a second `STREAM GAPS` footer below the phase
summary, with the same columns computed over the gaps between chunks:

```
STREAM GAPS  (597 gaps from 3 streams, 200 chunks, 600 SSE events)
MEASURE             min      p50      p90      p95      p99      max     mean    stdev
CHUNK_GAP           5ms      5ms      5ms      5ms    300ms    1.20s     13ms     87ms
  worst single gap 1.20s in run 2
```

That is the argument for the section in one row. The per-request `AVG_GAP`
column for those same runs reads `13ms` - a value the stream never produced.
The p50 says tokens normally arrive every 5ms, the p95 says the stalls are rare
rather than systemic, and the max says the worst one cost 1.2 seconds.

**It samples gaps, not requests.** The phase summary above it has one sample
per request, so at `-c 10` its p99 is just its max. Here the unit is one gap, so
a single 400-chunk response already carries 399 samples and the percentiles are
meaningful at `-c 1`. Two consequences worth knowing:

- Percentiles saturate on small samples. Below 100 gaps the p99 cell is
  literally the same observation as the max (below 20, so is p95; below 10, so
  is p90). The footer says so rather than letting three identical cells read as
  a plateau.
- Pooling weights each stream by its length, so a 900-chunk response
  contributes 45x the samples of a 20-chunk one. That is the right default for
  a fixed prompt; when responses differ in length the header shows the chunk
  range so you can see it.

A single stall in a long response never reaches the p99 cell at all: one bad gap
out of 597 is 0.17% of the samples, and p99 reports the 592nd-ranked value. So
the footer separately names the run that owned the single worst gap. That also tells you *which* request stalled, which pooling otherwise
hides: one pathological run among nine clean ones looks the same in the pooled
tail as ten mediocre ones.

**`EVENT_GAP` and batching.** A chunk is one TCP read, not one token. The tool
counts SSE frame terminators as chunks arrive, and when some chunk carried more
than one frame it adds a second row spreading each chunk's gap across the frames
that chunk delivered:

```
STREAM GAPS  (117 gaps from 3 streams, 40 chunks, 600 SSE events)
MEASURE             min      p50      p90      p95      p99      max     mean    stdev
CHUNK_GAP          50ms     50ms     50ms     50ms    600ms    600ms     64ms     87ms
EVENT_GAP          10ms     10ms     10ms     10ms    120ms    120ms     13ms     17ms
  worst single gap 600ms in run 3
```

Tokens are being generated every 10ms, but the client sees them five at a time
every 50ms - something between you and the model is batching frames.
`CHUNK_GAP` is what the UI feels, `EVENT_GAP` is what the model is doing. When
the server flushes one frame per write the two rows are identical, so only
`CHUNK_GAP` prints; **the appearance of `EVENT_GAP` at all is itself the
finding.**

Frame counting is skipped entirely on responses that are not
`Content-Type: text/event-stream`, so a chunked HTML page full of blank lines is
never miscounted as a stream of events.

