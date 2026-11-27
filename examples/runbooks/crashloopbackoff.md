# CrashLoopBackOff

CrashLoopBackOff means a container starts, exits, and is restarted again and again. The kubelet waits longer between restarts each time, up to five minutes, which is why the pod seems to hang between attempts.

## What to check

Read the logs of the previous run with `kubectl logs --previous`, because the current container may not have printed anything yet. Look at the exit code in `kubectl describe pod`. Common causes are a bad command or argument, a missing environment variable or config file, a dependency that is not reachable at startup, and a liveness probe that kills a healthy but slow container.

## Fixes

Correct the configuration, give the app time to start with an initial delay or a startup probe, and make startup failures print a clear message before exiting.
