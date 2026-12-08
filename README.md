<p align="center"><img src="ebook/en/assets/cover.jpg" height="450" width="auto" alt="Introduction to Kubernetes cover"></p>

<div align="center">
    <p>
        <a name="stars"><img src="https://img.shields.io/github/stars/bobbyiliev/introduction-to-kubernetes-ebook?style=for-the-badge"></a>
        <a name="forks"><img src="https://img.shields.io/github/forks/bobbyiliev/introduction-to-kubernetes-ebook?logoColor=green&style=for-the-badge"></a>
        <a name="contributions"><img src="https://img.shields.io/github/contributors/bobbyiliev/introduction-to-kubernetes-ebook?logoColor=green&style=for-the-badge"></a>
        <a name="license"><img src="https://img.shields.io/github/license/bobbyiliev/introduction-to-kubernetes-ebook?style=for-the-badge"></a>
    </p>
</div>

# Introduction to Kubernetes

A free, open-source eBook that teaches you Kubernetes. You will learn how to run your applications on a Kubernetes cluster: deploy them, connect them, give them configuration and storage, send traffic to them, scale them, and keep them healthy.

The book is for developers, system administrators, DevOps engineers and students who know the basics of containers and want to take the next step. You build a cluster on your own computer with [kind](https://kind.sigs.k8s.io/) and deploy a small web app, [the notes app](app), chapter by chapter. Later chapters cover Helm, debugging, security, GitOps with Argo CD and managed clusters in the cloud. Every command was run on Kubernetes 1.37, and the output in the book is real.

**If the book helps you, please give the repository a star.**

## Download

- **PDF**: [light theme](https://github.com/bobbyiliev/introduction-to-kubernetes-ebook/raw/main/ebook/en/export/introduction-to-kubernetes-light.pdf) or [dark theme](https://github.com/bobbyiliev/introduction-to-kubernetes-ebook/raw/main/ebook/en/export/introduction-to-kubernetes-dark.pdf)
- **EPUB** for e-readers: [introduction-to-kubernetes.epub](https://github.com/bobbyiliev/introduction-to-kubernetes-ebook/raw/main/ebook/en/export/introduction-to-kubernetes.epub)

Released versions are on the [releases page](https://github.com/bobbyiliev/introduction-to-kubernetes-ebook/releases).

## Chapters

- [About the book](ebook/en/content/000-about-the-book.md)

## Sponsors

Thank you to the sponsors who support this book.

- **[DevOps Daily](https://devops-daily.com/)**: hands-on DevOps tutorials, interactive simulators, quizzes and exercises, and a weekly newsletter. A good place to practice what you learn in this book.
- **[DigitalOcean](https://m.do.co/c/2a9bba940f39)**: when you are ready to run your apps on a real cluster, you can create a managed Kubernetes cluster on DigitalOcean with this referral link.
- **[DevDojo](https://devdojo.com?ref=bobbyiliev)**: tutorials, courses and a community for web developers.

## Build the eBook

The eBook is built with [Ibis Next](https://github.com/Hi-Folks/ibis-next). You need PHP 8.2 or newer and Composer.

```bash
composer global require hi-folks/ibis-next
cd ebook/en
ibis-next pdf          # PDF, light theme
ibis-next pdf dark     # PDF, dark theme
ibis-next epub         # EPUB
```

The files are saved in `ebook/en/export/`.

Every merge to `main` rebuilds the files. A new release is created by running the "Build eBooks" workflow from the Actions tab.

## About the author

My name is Bobby Iliev, and I have been working as a Linux DevOps Engineer since 2014. I am a Linux lover and a supporter of open source, and I believe in sharing knowledge.

Visit my blog at [bobbyiliev.com](https://bobbyiliev.com), follow me on X [@bobbyiliev\_](https://x.com/bobbyiliev_), or [buy me a coffee](https://www.buymeacoffee.com/bobbyiliev).

## Other eBooks

- [101 Linux Commands](https://github.com/bobbyiliev/101-linux-commands)
- [Introduction to Bash Scripting](https://github.com/bobbyiliev/introduction-to-bash-scripting)
- [Introduction to Git and GitHub](https://github.com/bobbyiliev/introduction-to-git-and-github-ebook)
- [Introduction to SQL](https://github.com/bobbyiliev/introduction-to-sql)
- [Introduction to Docker](https://github.com/bobbyiliev/introduction-to-docker-ebook)
- [Laravel tips and tricks](https://github.com/bobbyiliev/laravel-tips-and-tricks-ebook)

## Contributing

Contributions are welcome. Read [CONTRIBUTING.md](CONTRIBUTING.md) before you open a pull request.

## Star history

[![Star History Chart](https://api.star-history.com/svg?repos=bobbyiliev/introduction-to-kubernetes-ebook&type=date&legend=top-left)](https://www.star-history.com/#bobbyiliev/introduction-to-kubernetes-ebook&type=date&legend=top-left)

## License

[MIT](LICENSE)
