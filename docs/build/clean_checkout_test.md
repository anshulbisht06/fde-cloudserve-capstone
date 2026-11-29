# Clean-checkout test (B-18; acceptance criteria A1 and A12)

Done on 29 November 2026, 11:45 to 12:04 IST, on the development Mac (Intel, macOS Tahoe, Python 3.11). The
repository was cloned from GitHub into a new, empty folder (`~/Projects/cloudserve-clean-test`) at the commit
"Evaluation: validation after fixes, and the gate", and the README was followed as written.

| README step | Result |
|---|---|
| Get the code | Missing: the README had no clone step, so the `git clone` and `cd` commands were given separately. Added to the README after this test. |
| Setup on macOS or Linux (virtual environment, `pip install -r requirements.txt`, `.env` from `.env.example`) | Worked as written. The Groq key went in by copying the existing `.env`, which gives the same file as editing it by hand. |
| Check the model connection | Worked |
| Check that tickets load | Worked |
| Build the search index | Worked: a fresh index was built in the clone's own `storage/`. The embedding model was already downloaded on this Mac, so its first-time download (about 80 MB) was not exercised. |
| Run the tests | Completed without failures |
| Run the harness on 10 tickets (`--limit 10`) | Finished in 64.5 s: 6 answered, 4 escalated, 0 blocked; 32 decisions logged, reconciling exactly with the 10 tickets; no internal errors. Results in `evaluation/results/clean_machine_check10/`. |

**Same behaviour as the main folder.** All 10 tickets got the same outcome and the same routing rule as in the
validation run at 11:40, and 8 cited exactly the same passages. In the other 2 (VAL-0008 and VAL-0010) the
reply cited only the article's resolution section, where the earlier reply also cited its causes section. The
clone starts with an empty model cache, so these were fresh model calls: the wording of a reply can vary from
one call to the next, and the routing does not.

**Latency** without rate-limit waits: median 0.72 s, 95th percentile 1.24 s (NFR-01: under 3 s). One ticket
waited 57 s for the provider's rate limit, because the gate runs had used the minute's allowance shortly before.

**Changed after the test:** the README now starts with "Get the code" (clone the repository, or unzip the
submitted copy, and open a terminal in the project folder).

**Not covered here:** a machine where the embedding model has never been downloaded, and Windows. The tests
also run on a fresh Linux machine in GitHub Actions on every push (B-13).
