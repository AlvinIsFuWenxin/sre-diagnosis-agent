# Readiness probe failures

A pod can be Running but not Ready. While the readiness probe fails, the pod is removed from the Service endpoints and receives no traffic, even though the container has not crashed.

## What to check

Confirm the probe path and port match what the app really serves. Test the endpoint from inside the pod. Check whether the app needs longer to start than the probe allows, and whether the probe depends on a downstream service that is down, which can take every replica out at once.

## Fixes

Correct the path or port, add a startup probe for slow starting apps so the readiness probe only begins afterwards, and keep readiness checks cheap and local rather than calling dependencies.
