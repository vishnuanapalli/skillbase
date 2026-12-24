# Technical and paper research

"True as of today" is the whole job. Your memory of an API, a model or a benchmark may be older than the current release, so check it like any other claim.

## Steps

1. **Pin the version.** Which release, API date or model the person uses. If they did not say, assume the latest stable one and write that in the frame line.
2. **Go down this order and stop when the claim is settled for their version:**
   1. The official docs for that version.
   2. The code or the repository. The code is what runs, and docs lag behind it.
   3. Release notes, the changelog, open and closed issues.
   4. The paper itself.
   5. The benchmark's own page, with its date and setup.
   6. Blog posts and forum answers. These are leads, not sources for a key claim.
3. **If you can run it, run it.** Output from a command you ran in this session beats any page. List it as a source with a `file:` locator for the saved output, and say what you ran.
4. **Papers.** Read at least the abstract, the setup and the result you cite, and say which parts you read. Note whether it is a preprint or reviewed, and the data it was tested on.
5. **Benchmarks.** Give the number with its setup: dataset, version, hardware or settings. Numbers reported by the authors about their own work are one source. The second source is a reproduction or an independent leaderboard.
6. **Repositories.** Check the date of the last release, open issues about the feature, and the licence if they will use the code. Stars are not evidence.

## Key claims here

The behaviour or number they will rely on, and the version it holds for.

## Watch for

- Docs for another major version.
- Answers that use a removed or renamed API.
- A benchmark number copied without its setup.
- Two papers on one archive site: the script will warn that they share a site. They can still be separate sources. Say so under `## Not checked`.

## Shape of the answer

The answer for their version first. Then what changed recently, if that is why older pages disagree.
