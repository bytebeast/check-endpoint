# curl `-w` variables check-endpoint does not show

[Back to README](../README.md)

The [mapping from columns to curl `-w` variables](../README.md#mapping-to-curl--w-variables)
is on the README. These are the variables left out, and why.

| curl `-w`                                                                                         | Why check-endpoint doesn't show it                                                                                                |
| ------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------- |
| `time_queue`                                                                                      | Time spent queued in a multi handle before starting (curl 8.12.0). check-endpoint drives one handle at a time, so it is always ~0 |
| `remote_port`                                                                                     | The port from the URL, or the proxy's port. Nothing the URL doesn't already say                                                   |
| `local_ip`                                                                                        | The address of the machine running the probe. The same on every row                                                               |
| `conn_id`, `xfer_id`                                                                              | Not printed. With `--reuse`, consecutive runs share a `conn_id`; `num_connects` is what marks it (above)                          |
| `ssl_verify_result`, `proxy_ssl_verify_result`                                                    | A verification failure already shows as `<TLS-FAIL>` and the TLS FAILURE block names the cause in words                           |
| `tls_earlydata`                                                                                   | Only non-zero when TLS early data (0-RTT) is turned on, which check-endpoint never does                                           |
| `proxy_used`, `http_connect`                                                                      | No proxy reporting. A proxy picked up from `https_proxy` still works, and its `CONNECT` time lands in `PRE-TRANSFER`              |
| `size_upload`, `size_request`, `size_header`                                                      | Used internally to gate `UPLOAD` but not printed; the body you sent is the size of `-d`                                           |
| `speed_download`, `speed_upload`                                                                  | Derivable: `TOTAL_BYTES / BODY_DL`                                                                                                |
| `redirect_url`                                                                                    | Redirects are always followed, so the last response has nowhere left to go                                                        |
| `url_effective`, `method`, `scheme`, `url`, `url.*`, `urle.*`                                     | What you typed. Redirects show up in the `REDIRECT` column, but the final URL isn't printed                                       |
| `referer`                                                                                         | Only set by `--referer` or auto-referer, neither of which exists here                                                             |
| `num_headers`                                                                                     | Header values are what matter, and `--show-headers` prints those                                                                  |
| `num_retries`                                                                                     | There is no retry option; every run is one attempt                                                                                |
| `size_delivered`                                                                                  | Bytes written out after decoding. check-endpoint never asks for compression, so it equals `TOTAL_BYTES`                           |
| `filename_effective`, `ftp_entry_path`, `output`, `stdout`, `stderr`, `onerror`, `urlnum`, `json` | curl command-line plumbing (output files, FTP, `--next` sequences), not something measured about the request                      |

