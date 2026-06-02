# Mobeats Knowledge Base

Plataforma de gestión del conocimiento con capacidades RAG (Retrieval-Augmented Generation)
orientada a equipos de QA y producto. Arquitectura hexagonal Python/FastAPI, Kubernetes-native,
cloud-agnostic (Docker Desktop local ↔ AWS EKS en producción).

---

## Prerrequisitos

| Herramienta | Versión mínima | Instalación |
|-------------|----------------|-------------|
| [uv](https://docs.astral.sh/uv/) | ≥0.5 | `curl -LsSf https://astral.sh/uv/install.sh \| sh` |
| [task](https://taskfile.dev) | ≥3.0 | `scoop install task` / `brew install go-task` |
| [kubectl](https://kubernetes.io/docs/tasks/tools/) | ≥1.28 | Incluido con Docker Desktop |
| [helm](https://helm.sh/docs/intro/install/) | ≥3.14 | `scoop install helm` / `brew install helm` |
| [docker](https://www.docker.com/products/docker-desktop/) | Docker Desktop ≥4.x con K8s habilitado | Ver `docs/setup/local-k8s.md` |
| [lens](https://k8slens.dev/) | ≥2024 | Descarga desde k8slens.dev |

---

## Instalación

```bash
# 1. Clonar el repositorio
git clone https://git.mobeats.com.ar/mobeatsproducts/ai-knowledgebase.git
cd ai-knowledgebase

# 2. Instalar dependencias del backend
uv sync --directory apps/backend

# 3. Ver tareas disponibles
task --list
```

---

## Desarrollo local

```bash
# Activar contexto de Kubernetes local (Docker Desktop)
task context

# Levantar el stack completo en el cluster local
task up

# Levantar con perfil RAM-restringido (recomendado para dev diario con <16GB RAM)
task up:minimal

# Correr linting (ruff + mypy + import-linter)
task lint

# Correr tests
task test

# Ver logs de un componente
task logs -- api

# Bajar el stack
task down
```

Ver `docs/setup/local-k8s.md` para la guía completa de configuración del cluster Kubernetes local.

---

## Arquitectura

El backend sigue una arquitectura hexagonal estricta: el dominio es puro (cero SDKs externos),
los puertos definen contratos por protocolo (S3 API, OIDC, Redis protocol), y los adaptadores
son el único lugar donde viven los SDKs de terceros.

- Documentación: [`docs/architecture/mobeats-knowledgebase-architecture.md`](docs/architecture/mobeats-knowledgebase-architecture.md)
- Diseño técnico de fundación: [`openspec/changes/bloque-0-fundacion/design.md`](openspec/changes/bloque-0-fundacion/design.md)

```
api → application → ports ← infrastructure/adapters
               ↓
            domain  (puro: solo stdlib + pydantic)
```

El swap local↔AWS se hace únicamente cambiando el archivo de values de Helm:
- `values-local.yaml` → servicios in-cluster (CloudNativePG, OpenSearch, Redis, MinIO)
- `values-aws.yaml` → servicios gestionados de AWS (RDS, ElastiCache, OpenSearch Service, S3)

---

## ADRs

Las decisiones de arquitectura están documentadas en [`docs/adr/`](docs/adr/).

Decisiones clave de B0:
- [ADR-001](docs/adr/ADR-001-python-fastapi-backend.md) — Backend: Python + FastAPI
- [ADR-008](docs/adr/ADR-008-queue-arq.md) — Cola de tareas: Arq
- [ADR-011](docs/adr/ADR-011-cloudnativepg-official-charts.md) — Postgres+pgvector: CloudNativePG
- [ADR-012](docs/adr/ADR-012-package-manager-uv.md) — Package manager: uv
- [ADR-013](docs/adr/ADR-013-task-runner-taskfile.md) — Task runner: Taskfile
- [ADR-015](docs/adr/ADR-015-local-k8s-docker-desktop-lens.md) — K8s local: Docker Desktop + Lens

---

## Getting started (GitLab)

To make it easy for you to get started with GitLab, here's a list of recommended next steps.

Already a pro? Just edit this README.md and make it your own. Want to make it easy? [Use the template at the bottom](#editing-this-readme)!

## Add your files

- [ ] [Create](https://docs.gitlab.com/ee/user/project/repository/web_editor.html#create-a-file) or [upload](https://docs.gitlab.com/ee/user/project/repository/web_editor.html#upload-a-file) files
- [ ] [Add files using the command line](https://docs.gitlab.com/topics/git/add_files/#add-files-to-a-git-repository) or push an existing Git repository with the following command:

```
cd existing_repo
git remote add origin https://git.mobeats.com.ar/mobeatsproducts/ai-knowledgebase.git
git branch -M main
git push -uf origin main
```

## Integrate with your tools

- [ ] [Set up project integrations](https://git.mobeats.com.ar/mobeatsproducts/ai-knowledgebase/-/settings/integrations)

## Collaborate with your team

- [ ] [Invite team members and collaborators](https://docs.gitlab.com/ee/user/project/members/)
- [ ] [Create a new merge request](https://docs.gitlab.com/ee/user/project/merge_requests/creating_merge_requests.html)
- [ ] [Automatically close issues from merge requests](https://docs.gitlab.com/ee/user/project/issues/managing_issues.html#closing-issues-automatically)
- [ ] [Enable merge request approvals](https://docs.gitlab.com/ee/user/project/merge_requests/approvals/)
- [ ] [Set auto-merge](https://docs.gitlab.com/user/project/merge_requests/auto_merge/)

## Test and Deploy

Use the built-in continuous integration in GitLab.

- [ ] [Get started with GitLab CI/CD](https://docs.gitlab.com/ee/ci/quick_start/)
- [ ] [Analyze your code for known vulnerabilities with Static Application Security Testing (SAST)](https://docs.gitlab.com/ee/user/application_security/sast/)
- [ ] [Deploy to Kubernetes, Amazon EC2, or Amazon ECS using Auto Deploy](https://docs.gitlab.com/ee/topics/autodevops/requirements.html)
- [ ] [Use pull-based deployments for improved Kubernetes management](https://docs.gitlab.com/ee/user/clusters/agent/)
- [ ] [Set up protected environments](https://docs.gitlab.com/ee/ci/environments/protected_environments.html)

***

# Editing this README

When you're ready to make this README your own, just edit this file and use the handy template below (or feel free to structure it however you want - this is just a starting point!). Thanks to [makeareadme.com](https://www.makeareadme.com/) for this template.

## Suggestions for a good README

Every project is different, so consider which of these sections apply to yours. The sections used in the template are suggestions for most open source projects. Also keep in mind that while a README can be too long and detailed, too long is better than too short. If you think your README is too long, consider utilizing another form of documentation rather than cutting out information.

## Name
Choose a self-explaining name for your project.

## Description
Let people know what your project can do specifically. Provide context and add a link to any reference visitors might be unfamiliar with. A list of Features or a Background subsection can also be added here. If there are alternatives to your project, this is a good place to list differentiating factors.

## Badges
On some READMEs, you may see small images that convey metadata, such as whether or not all the tests are passing for the project. You can use Shields to add some to your README. Many services also have instructions for adding a badge.

## Visuals
Depending on what you are making, it can be a good idea to include screenshots or even a video (you'll frequently see GIFs rather than actual videos). Tools like ttygif can help, but check out Asciinema for a more sophisticated method.

## Installation
Within a particular ecosystem, there may be a common way of installing things, such as using Yarn, NuGet, or Homebrew. However, consider the possibility that whoever is reading your README is a novice and would like more guidance. Listing specific steps helps remove ambiguity and gets people to using your project as quickly as possible. If it only runs in a specific context like a particular programming language version or operating system or has dependencies that have to be installed manually, also add a Requirements subsection.

## Usage
Use examples liberally, and show the expected output if you can. It's helpful to have inline the smallest example of usage that you can demonstrate, while providing links to more sophisticated examples if they are too long to reasonably include in the README.

## Support
Tell people where they can go to for help. It can be any combination of an issue tracker, a chat room, an email address, etc.

## Roadmap
If you have ideas for releases in the future, it is a good idea to list them in the README.

## Contributing
State if you are open to contributions and what your requirements are for accepting them.

For people who want to make changes to your project, it's helpful to have some documentation on how to get started. Perhaps there is a script that they should run or some environment variables that they need to set. Make these steps explicit. These instructions could also be useful to your future self.

You can also document commands to lint the code or run tests. These steps help to ensure high code quality and reduce the likelihood that the changes inadvertently break something. Having instructions for running tests is especially helpful if it requires external setup, such as starting a Selenium server for testing in a browser.

## Authors and acknowledgment
Show your appreciation to those who have contributed to the project.

## License
For open source projects, say how it is licensed.

## Project status
If you have run out of energy or time for your project, put a note at the top of the README saying that development has slowed down or stopped completely. Someone may choose to fork your project or volunteer to step in as a maintainer or owner, allowing your project to keep going. You can also make an explicit request for maintainers.
