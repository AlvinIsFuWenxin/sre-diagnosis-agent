#!/usr/bin/env bash
# Local kind cluster for the read-only cluster tools. Uses its own kubeconfig, never ~/.kube/config.
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
export KUBECONFIG="$root/.kind/kubeconfig"
name=sre-agent
mkdir -p "$root/.kind"
if kind get clusters 2>/dev/null | grep -qx "$name"; then
  echo "cluster $name exists"
else
  timeout 600 kind create cluster --name "$name" --kubeconfig "$KUBECONFIG" --wait 120s
fi
echo "use: kubectl --kubeconfig $KUBECONFIG --context kind-$name ..."
# Nodes inherit the host proxy setting and cannot pull through it, so load the image from the host.
docker image inspect busybox:1.36 >/dev/null 2>&1 || timeout 120 docker pull busybox:1.36
timeout 120 kind load docker-image busybox:1.36 --name "$name"
kubectl apply -f "$root/examples/k8s/demo.yaml" --kubeconfig "$KUBECONFIG" --context "kind-$name"
