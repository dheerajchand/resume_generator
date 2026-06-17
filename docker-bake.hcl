// Consumed by the cluster's `sites-build-bake` Tekton Task
// (`docker buildx bake --file docker-bake.hcl --push`).
//
// REGISTRY + TAG are set by the Task script before invoking bake.
// Defaults below let `docker buildx bake` work for local one-off builds.

variable "REGISTRY" {
  default = "localhost:32000"
}

variable "TAG" {
  default = "latest"
}

group "default" {
  targets = ["resume-generator"]
}

target "resume-generator" {
  context    = "."
  dockerfile = "Dockerfile"
  tags       = ["${REGISTRY}/resume-generator:${TAG}"]
  platforms  = ["linux/amd64"]
}
