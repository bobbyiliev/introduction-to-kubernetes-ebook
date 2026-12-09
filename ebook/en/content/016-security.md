# Security

A cluster runs many applications for many people, so you need to control two things: who can change what through the Kubernetes API, and what a container can do when it runs. This chapter covers the basics of both: RBAC, ServiceAccounts, Pod Security Admission, the `securityContext`, NetworkPolicies and safe images.

You need the kind cluster with the notes Deployment and Service, the `postgres-credentials` Secret and the `postgres` StatefulSet from the chapters from Your First Cluster to Storage and StatefulSets.

## Users, ServiceAccounts and RBAC

Every request to the API server comes from someone. People are users, and Kubernetes does not store them: a user is a name in a client certificate or in a token from your company login. Programs that run in the cluster use a ServiceAccount, which is a Kubernetes object in a namespace.

RBAC (role-based access control) then decides if the request is allowed. A **Role** lists the allowed verbs (`get`, `list`, `delete`) on resources (`pods`, `secrets`) in one namespace. A **ClusterRole** does the same for the whole cluster. A **RoleBinding** gives a Role or ClusterRole to users, groups or ServiceAccounts in one namespace, and a **ClusterRoleBinding** gives a ClusterRole in all namespaces. RBAC has no "deny" rules: anything not allowed is forbidden.

![In the default namespace, the RoleBinding notes-viewer-pod-reader gives the Role pod-reader, which allows get, list and watch on pods and pods/log, to the ServiceAccount notes-viewer](../assets/images/rbac.png)

A monitoring script should read the notes Pods and their logs, and nothing else. Save this as `rbac.yaml`:

```yaml
apiVersion: v1
kind: ServiceAccount
metadata:
  name: notes-viewer
---
apiVersion: rbac.authorization.k8s.io/v1
kind: Role
metadata:
  name: pod-reader
rules:
  - apiGroups: [""]
    resources: ["pods", "pods/log"]
    verbs: ["get", "list", "watch"]
---
apiVersion: rbac.authorization.k8s.io/v1
kind: RoleBinding
metadata:
  name: notes-viewer-pod-reader
subjects:
  - kind: ServiceAccount
    name: notes-viewer
    namespace: default
roleRef:
  kind: Role
  name: pod-reader
  apiGroup: rbac.authorization.k8s.io
```

`apiGroups: [""]` is the core API group, where Pods, Services and Secrets live. Deployments are in the `apps` group. Apply the file:

```bash
kubectl apply -f rbac.yaml
```

```text
serviceaccount/notes-viewer created
role.rbac.authorization.k8s.io/pod-reader created
rolebinding.rbac.authorization.k8s.io/notes-viewer-pod-reader created
```

`kubectl auth can-i` asks the API server if an action is allowed. As an admin, you can ask on behalf of someone else with `--as`. A ServiceAccount's user name is `system:serviceaccount:NAMESPACE:NAME`:

```bash
kubectl auth can-i list pods --as=system:serviceaccount:default:notes-viewer
kubectl auth can-i delete pods --as=system:serviceaccount:default:notes-viewer
kubectl auth can-i list pods --as=system:serviceaccount:default:notes-viewer -n kube-system
```

```text
yes
no
no
```

The last answer is `no` because a Role only works in its own namespace. `--as` works with other commands too: `kubectl delete pod postgres-0 --as=system:serviceaccount:default:notes-viewer` fails with `Error from server (Forbidden)` and the reason.

Kubernetes comes with ClusterRoles for common cases: `view` (read most things, but not Secrets), `edit`, `admin` and `cluster-admin`. To give a teammate read access to one namespace, bind `view` there with a RoleBinding. Give each person and program only the access it needs, and keep `cluster-admin` for a few administrators. See the [RBAC docs](https://kubernetes.io/docs/reference/access-authn-authz/rbac/) for more.

Every Pod runs as a ServiceAccount, by default the `default` ServiceAccount of its namespace. Kubernetes mounts a short-lived token for it in `/var/run/secrets/kubernetes.io/serviceaccount`, and the kubelet renews it before it expires. With this token, a program in the Pod can call the API server with the rights of its ServiceAccount. A script outside the cluster can get a token with `kubectl create token notes-viewer --duration=1h`. The notes app never talks to the API server, so it does not need a token, and a token an attacker cannot find is a token they cannot use. Turn it off with `automountServiceAccountToken: false` in the Pod template's `spec` in `notes-deployment.yaml`. Programs that do need the API, such as a CI job, should get their own ServiceAccount with a small Role, as `notes-viewer` has. Do not give extra rights to the `default` ServiceAccount, because every Pod in the namespace uses it.

## Pod Security Admission

A container can ask for dangerous settings: run as root, use the host's network or file system, or run privileged with full access to the node. Pod Security Admission checks every new Pod against one of three levels: `privileged` (no limits), `baseline` (blocks the known dangerous settings) and `restricted` (also requires a non-root user, no privilege escalation, no Linux capabilities and a seccomp profile). You choose the level per namespace with a label. The mode in the label says what happens to a Pod that breaks the rules: `enforce` rejects it, `warn` shows a warning, and `audit` writes it to the audit log. Create a namespace that enforces `restricted` with `kubectl create namespace secure` and `kubectl label namespace secure pod-security.kubernetes.io/enforce=restricted`. Then save a plain notes Pod as `notes-pod.yaml`:

```yaml
apiVersion: v1
kind: Pod
metadata:
  name: notes
  namespace: secure
spec:
  containers:
    - name: notes
      image: notes:1.0
```

```bash
kubectl apply -f notes-pod.yaml
```

```text
Error from server (Forbidden): error when creating "notes-pod.yaml": pods "notes" is forbidden: violates PodSecurity "restricted:latest": allowPrivilegeEscalation != false (container "notes" must set securityContext.allowPrivilegeEscalation=false), unrestricted capabilities (container "notes" must set securityContext.capabilities.drop=["ALL"]), runAsNonRoot != true (pod or container "notes" must set securityContext.runAsNonRoot=true), seccompProfile (pod or container "notes" must set securityContext.seccompProfile.type to "RuntimeDefault" or "Localhost")
```

## A securityContext for the notes app

The Pod was never created, and the message lists every setting it is missing. The `securityContext` field sets these options for the whole Pod or for one container. Add them to `notes-pod.yaml`:

```yaml
spec:
  securityContext:
    runAsNonRoot: true
    seccompProfile:
      type: RuntimeDefault
  containers:
    - name: notes
      image: notes:1.0
      securityContext:
        allowPrivilegeEscalation: false
        readOnlyRootFilesystem: true
        capabilities:
          drop: ["ALL"]
```

- `runAsNonRoot: true` refuses to start the container as root. The notes Dockerfile has `USER 10001`, so it passes.
- `seccompProfile: RuntimeDefault` blocks rare and risky system calls.
- `allowPrivilegeEscalation: false` stops a process from getting more rights than its parent, for example through a setuid program.
- `readOnlyRootFilesystem: true` makes the image's files read-only, so an attacker cannot change the app. If your app writes temporary files, mount an `emptyDir` volume at `/tmp`.
- `capabilities: drop: ["ALL"]` removes all Linux capabilities, the pieces of root power such as changing file owners. A web server on port 8080 needs none of them.

Apply the file again and check what the container can do:

```bash
kubectl apply -f notes-pod.yaml
kubectl exec -n secure notes -- id
kubectl exec -n secure notes -- touch /app/test
```

```text
pod/notes created
uid=10001 gid=0(root) groups=0(root)
touch: cannot touch '/app/test': Read-only file system
command terminated with exit code 1
```

Add the same two `securityContext` blocks to the Pod template in `notes-deployment.yaml` and apply it. To find out which Pods would break a level before you enforce it, use a server-side dry run:

```bash
kubectl label --dry-run=server --overwrite namespace default pod-security.kubernetes.io/enforce=restricted
```

```text
Warning: existing pods in namespace "default" violate the new PodSecurity enforce level "restricted:latest"
Warning: postgres-0: allowPrivilegeEscalation != false, unrestricted capabilities, runAsNonRoot != true, seccompProfile
namespace/default labeled (server dry run)
```

Only `postgres-0` is left. The `postgres` image starts as root and then switches users, so it does not meet `restricted`. Keep the `default` namespace at `baseline`, or move the database to a namespace with its own level. Delete the test namespace with `kubectl delete namespace secure`.

## NetworkPolicy

By default, every Pod can connect to every other Pod. A NetworkPolicy limits that. It selects Pods by label and lists the traffic they may receive (`ingress`) or send (`egress`). Once a policy selects a Pod, everything the policies do not allow is blocked. kind's network plugin, kindnet, enforces NetworkPolicies. On other clusters, check the network plugin's docs, because a plugin without support accepts policies and ignores them.

Start by blocking all incoming traffic to every Pod in the namespace (`podSelector: {}`). Save this as `default-deny.yaml`:

```yaml
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  name: default-deny-ingress
spec:
  podSelector: {}
  policyTypes:
    - Ingress
```

Apply it with `kubectl apply -f default-deny.yaml`. Half a minute later the notes Pods show `0/1`, because they cannot reach the database and fail their readiness probe. The probes themselves still work, because traffic from a node to its own Pods is always allowed. Now open the paths the app needs. Save this as `notes-policies.yaml`:

```yaml
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  name: postgres-allow-notes
spec:
  podSelector:
    matchLabels:
      app: postgres
  policyTypes:
    - Ingress
  ingress:
    - from:
        - podSelector:
            matchLabels:
              app: notes
      ports:
        - port: 5432
---
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  name: notes-allow-http
spec:
  podSelector:
    matchLabels:
      app: notes
  policyTypes:
    - Ingress
  ingress:
    - ports:
        - port: 8080
```

The first policy lets Pods with `app: notes` connect to `postgres` on port 5432. The second lets anyone, including the Envoy Gateway Pods from the Gateway API chapter, connect to the notes app on port 8080: a rule with `ports` but no `from` allows every source. Apply the file:

```bash
kubectl apply -f notes-policies.yaml
```

```text
networkpolicy.networking.k8s.io/postgres-allow-notes created
networkpolicy.networking.k8s.io/notes-allow-http created
```

A few seconds later the notes Pods are ready again, and any other Pod is still kept away from the database. Policies add up: a connection is allowed if any policy that selects the Pod allows it. Test it from a temporary Pod, which has no `app: notes` label:

```bash
kubectl run tmp --image=busybox:1.37 --rm -it --restart=Never -q -- \
  sh -c "nc -z -w 3 postgres 5432 && echo open || echo blocked"
```

```text
blocked
```

The [NetworkPolicy docs](https://kubernetes.io/docs/concepts/services-networking/network-policies/) cover egress rules and namespace selectors.

## Safe images

The cluster runs whatever is in your images, so keep them clean:

- Pin versions. Use a tag such as `postgres:19`, never `latest`. For the strongest pin, use a digest, which names one exact image, such as `busybox:1.37@sha256:a7dbc319b1438115a207e11930dc4bb3e643dcb3ec0bdd694bb36cd8fad289ec`. A tag can be moved to a new image, a digest cannot. `docker inspect --format '{{index .RepoDigests 0}}' busybox:1.37` prints the digest of an image you pulled.
- Use small base images and a non-root `USER`, as the notes Dockerfile does, and never put secrets in an image.
- Scan images for known vulnerabilities, and rebuild them often to get the fixes.

[Trivy](https://trivy.dev/) is a free scanner. It compares the packages in an image with databases of known vulnerabilities, called CVEs. After you install it, scan the notes image for the serious ones:

```bash
trivy image --severity HIGH,CRITICAL notes:1.0
```

```text
...
notes:1.0 (debian 13.8)
=======================
Total: 54 (HIGH: 54, CRITICAL: 0)
...
```

A table lists each finding with its package, installed version and fixed version, and a second table covers the Python packages. Most of the Debian findings have no fix yet. `--ignore-unfixed` hides those, which leaves 7 that a rebuild on a newer base image fixes. Run a scanner in your CI pipeline, so an image with a critical vulnerability never reaches the cluster.

To sum up: RBAC controls who can do what through the API, Pod Security Admission and a `securityContext` limit what a container can do, and NetworkPolicies limit who it can talk to. In the next chapter you stop running `kubectl apply` by hand and let Argo CD deploy from Git.
