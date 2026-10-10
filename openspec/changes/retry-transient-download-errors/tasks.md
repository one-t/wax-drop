## 1. Implementation

- [x] 1.1 Retry yt-dlp on HTTP 403 (delays 5s, 15s) in `download_track`
- [x] 1.2 Count failures in `sync` and report them in the summary

## 2. Tests

- [x] 2.1 403 then success; persistent 403; non-403 not retried
- [x] 2.2 All-fail sync summary

## 3. Recover the library

- [ ] 3.1 After the running sync ends: `auto-dj retry`, `auto-dj sync --workers 1`; compare failed counts
