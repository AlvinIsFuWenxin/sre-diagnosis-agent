# Node NotReady

A node is NotReady when the control plane stops receiving healthy status from its kubelet. Pods on it are eventually evicted and rescheduled elsewhere.

## What to check

Run `kubectl describe node` and read the conditions: MemoryPressure, DiskPressure, PIDPressure and Ready. On the machine, check that the kubelet and the container runtime are running (`journalctl -u kubelet`), that the disk is not full, and that the node can reach the API server over the network.

## Fixes

Free disk space, restart the kubelet or runtime, repair the network path, or cordon and drain the node and replace it if it cannot recover.
