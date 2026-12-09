# Wrap Up

You have reached the end of this book. You started with a container on your own computer and finished with an application that runs on a cluster. The notes app now runs as a Deployment with several copies, behind a Service and a Gateway, with its settings in a ConfigMap, its password in a Secret and its data in a PostgreSQL StatefulSet. It has health checks and resource limits, scales with the load, backs up its database every night, and can be installed with Helm or Kustomize and kept in sync from Git with Argo CD.

You also learned how to find out why a Pod does not start, how to limit what users and Pods can do, and how to run the same manifests on a managed cluster in the cloud.

## Next steps

* **Run something of your own.** Take an application you know, write a Deployment and a Service for it, and run it on kind. Then add the pieces from this book one at a time: configuration, a database, health checks, autoscaling. Real projects teach more than any book.
* **Add monitoring.** This book used `kubectl logs`, `kubectl top` and events. In production you collect metrics and logs from the whole cluster. Prometheus and Grafana are the most common open-source tools for this, and OpenTelemetry is the standard way to collect traces and metrics from your applications.
* **Read the official docs.** The [Kubernetes documentation](https://kubernetes.io/docs/home/) is the full reference for every object in this book. The [Concepts](https://kubernetes.io/docs/concepts/) section is a good place to read next.
* **Get certified.** If you want to prove your skills, the Linux Foundation offers the Certified Kubernetes Application Developer (CKAD) and Certified Kubernetes Administrator (CKA) exams. Both are hands-on and use the same kubectl commands you used in this book.
* **Practice DevOps skills.** [DevOps Daily](https://devops-daily.com/) has hands-on tutorials, exercises and quizzes on Kubernetes, Docker, Linux and CI/CD.

## Contribute

This book is open source. If it helped you, star the project on [GitHub](https://github.com/bobbyiliev/introduction-to-kubernetes-ebook). If you find a mistake or have an idea for a better example, open an issue or a pull request.

If you deploy something to Kubernetes that you are proud of, share it on X and tag [@bobbyiliev_](https://x.com/bobbyiliev_).

## Other eBooks

* [101 Linux Commands](https://github.com/bobbyiliev/101-linux-commands)
* [Introduction to Git and GitHub](https://github.com/bobbyiliev/introduction-to-git-and-github-ebook)
* [Introduction to Bash Scripting](https://github.com/bobbyiliev/introduction-to-bash-scripting)
* [Introduction to SQL](https://github.com/bobbyiliev/introduction-to-sql)
* [Introduction to Docker](https://github.com/bobbyiliev/introduction-to-docker-ebook)

Thank you for reading, and good luck with your clusters.
