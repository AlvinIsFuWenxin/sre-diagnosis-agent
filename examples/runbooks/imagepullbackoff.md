# ImagePullBackOff

ImagePullBackOff, preceded by ErrImagePull, means the node could not download the container image. The kubelet retries with growing delays.

## What to check

Run `kubectl describe pod` and read the pull error in the events. Typical causes: a typo in the image name or tag, a tag that was never pushed, a private registry without credentials (the pod needs an `imagePullSecret`), a registry that is unreachable from the node, and registry rate limits.

## Fixes

Fix the name or tag, create the pull secret in the same namespace as the pod and reference it, or mirror the image to a registry the cluster can reach.
