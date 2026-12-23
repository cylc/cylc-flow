# System Acceptance Tests

This is a Cylc workflow that automates the running of
[platform-specific Cylc functional tests](https://github.com/cylc/cylc-flow/blob/master/tests/functional/README.md#how-to-run-non-generic-tests)
(i.e, system acceptance tests), an activity typically undertaken around
release-time.

It's similar to the "run-functional-tests" GitHub workflow, just implemented as
a Cylc workflow, and configured to use whatever
[test platforms](https://github.com/cylc/cylc-flow/blob/master/tests/functional/README.md#test-platform-names)
you have configured locally.

The workflow runs the full remote test matrix i.e, it will run each remote
functional test with *every* compatible platform.


### Usage

```bash
conda activate <my-cylc-env>

# run all tests
cylc vip

# run specified tests
cylc vip -z tasks=tests/functional/remote,tests/functional/cylc-poll
```
