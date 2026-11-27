# OOMKilled

A container is OOMKilled when it uses more memory than its limit and the kernel kills it. The container exits with code 137 and `kubectl describe pod` shows `Last State: Terminated, Reason: OOMKilled`.

## What to check

Compare the memory limit with real usage over time. A steady climb points to a leak; a sudden spike points to a large request or batch job. Runtimes with their own heap, such as the JVM, need a heap size below the container limit.

## Fixes

Raise the memory limit if usage is legitimate, set requests close to limits so the scheduler places the pod on a node with room, or fix the leak. Restarting only hides the problem.
