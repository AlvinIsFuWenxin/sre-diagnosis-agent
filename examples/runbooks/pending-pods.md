# Pods stuck in Pending

A Pending pod has been accepted by the API server but the scheduler has not placed it on a node. The events from `kubectl describe pod` show `FailedScheduling` with the reason.

## Common reasons

Not enough CPU or memory on any node for the pod's requests. A node selector or affinity rule that no node satisfies. A taint on the nodes that the pod does not tolerate. A PersistentVolumeClaim that is not bound yet.

## Fixes

Lower the requests, add capacity or enable the cluster autoscaler, relax the selector or add a toleration, and check that the storage class can provision the volume.
