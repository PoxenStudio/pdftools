.PHONY: all web web-install docker docker-local build setup-multiarch build-multiarch build-base build-base-multiarch push push-base serve clean wheels wheels-force pdfcpu pdfcpu-amd64 pdfcpu-arm64

VER := $(shell git branch --show-current | tr '/' '-')
ifeq ($(VER),)
VER := dev
endif

IMAGE ?= poxenstudio/pdftools
BUILDER := shukubuilder
ARCH := $(shell uname -m)
PLATFORM ?= linux/$(shell if [ "$(ARCH)" = "x86_64" ]; then echo "amd64"; elif [ "$(ARCH)" = "aarch64" ] || [ "$(ARCH)" = "arm64" ]; then echo "arm64"; else echo "amd64"; fi)
REGISTRY ?= docker.1ms.run
BASE_IMAGE_NAME ?= poxenstudio/pdftools_base
BASE_IMAGE ?= $(REGISTRY)/$(BASE_IMAGE_NAME):latest
PACKAGES_DIR ?= packages
PIP_CACHE_DIR ?= $(CURDIR)/.cache/pip
PDFCPU_PLATFORM ?= $(patsubst linux/%,%,$(PLATFORM))
WHEELS_IMAGE ?= $(REGISTRY)/python:3.12-slim-bookworm
PDFCPU_VERSION ?= v0.16.4
PDFCPU_BASE_URL ?=
PREFETCH_MODELS ?= 0
MODEL_MIRROR ?= modelscope
BUILD_COUNTRY ?= CN
BUILD_ARGS := --build-arg REGISTRY=$(REGISTRY) --build-arg BASE_IMAGE=$(BASE_IMAGE) --build-arg BUILD_COUNTRY=$(BUILD_COUNTRY) --build-arg GIT_VERSION=$(VER) --build-arg PREFETCH_MODELS=$(PREFETCH_MODELS) --build-arg MODEL_MIRROR=$(MODEL_MIRROR)
BASE_BUILD_ARGS := --build-arg REGISTRY=$(REGISTRY) --build-arg BUILD_COUNTRY=$(BUILD_COUNTRY) --build-arg PDFCPU_VERSION=$(PDFCPU_VERSION) --build-arg PDFCPU_BASE_URL=$(PDFCPU_BASE_URL)

all: docker

wheels: wheels-$(patsubst linux/%,%,$(PLATFORM))

wheels-arm64: $(PACKAGES_DIR)/arm64/.wheels-complete
wheels-amd64: $(PACKAGES_DIR)/amd64/.wheels-complete

wheels-force:
	rm -f $(PACKAGES_DIR)/*/*.whl $(PACKAGES_DIR)/*/.wheels-complete
	$(MAKE) wheels

$(PACKAGES_DIR)/arm64/.wheels-complete: requirements-docling.txt requirements-mineru.txt requirements-paddleocr.txt pyproject.toml README.md
	$(call download_wheels,arm64,linux/arm64)
	@touch $@

$(PACKAGES_DIR)/amd64/.wheels-complete: requirements-docling.txt requirements-mineru.txt requirements-paddleocr.txt pyproject.toml README.md
	$(call download_wheels,amd64,linux/amd64)
	@touch $@

define download_wheels
	mkdir -p $(PACKAGES_DIR)/$(1) $(PIP_CACHE_DIR)
	docker run --rm --platform $(2) \
		-v "$(PIP_CACHE_DIR):/root/.cache/pip" \
		-v "$(CURDIR)/$(PACKAGES_DIR)/$(1):/wheels" \
		-v "$(CURDIR):/src:ro" \
		-w /tmp \
		$(WHEELS_IMAGE) sh -c 'cp -a /src /tmp/src && cd /tmp/src \
		&& pip download --find-links=/wheels --dest /wheels --only-binary=:all: "setuptools>=69" wheel \
		&& pip download --find-links=/wheels --dest /wheels --only-binary=:all: -r requirements-docling.txt \
		&& pip download --find-links=/wheels --dest /wheels --only-binary=:all: -r requirements-mineru.txt \
		&& if [ "$(2)" = "linux/amd64" ]; then pip download --find-links=/wheels --dest /wheels --only-binary=:all: -r requirements-paddleocr.txt; fi \
		&& pip download --find-links=/wheels --dest /wheels --only-binary=:all: .'
endef

define download_pdfcpu
	@dir="$(PACKAGES_DIR)/$(1)/pdfcpu"; \
	arch="$(2)"; \
	base_url="$(or $(PDFCPU_BASE_URL),https://github.com/pdfcpu/pdfcpu/releases/download/$(PDFCPU_VERSION))"; \
	archive="pdfcpu_$(patsubst v%,%,$(PDFCPU_VERSION))_Linux_$${arch}.tar.xz"; \
	mkdir -p "$$dir"; \
	if [ -s "$$dir/$$archive" ] && [ -s "$$dir/checksums.txt" ]; then \
		echo "pdfcpu $$archive 已缓存: $$dir"; \
		exit 0; \
	fi; \
	if command -v sha256sum >/dev/null 2>&1; then sum="sha256sum"; else sum="shasum -a 256"; fi; \
	if curl -fsSL --retry 5 --retry-all-errors -o "$$dir/checksums.txt" "$$base_url/checksums.txt" \
		&& curl -fsSL --retry 5 --retry-all-errors -o "$$dir/$$archive" "$$base_url/$$archive" \
		&& (cd "$$dir" && grep " $$archive$$" checksums.txt | $$sum -c -); then \
		echo "pdfcpu $$archive 已缓存: $$dir"; \
	else \
		rm -f "$$dir/$$archive"; \
		echo "警告: pdfcpu 下载失败，构建镜像时将再尝试一次" >&2; \
	fi
endef

pdfcpu: pdfcpu-$(PDFCPU_PLATFORM)

pdfcpu-amd64:
	$(call download_pdfcpu,amd64,x86_64)

pdfcpu-arm64:
	$(call download_pdfcpu,arm64,arm64)

web-install:
	cd web && npm ci

web: web-install
	cd web && npm run build

docker:
	docker build --pull --platform=$(PLATFORM) $(BUILD_ARGS) -f Dockerfile -t $(IMAGE):latest -t $(IMAGE):$(VER) --target production .

# 使用本地构建的 pdftools_base，无需先推送基础镜像
docker-local:
	docker build --platform=$(PLATFORM) $(BUILD_ARGS) --build-arg BASE_IMAGE=$(BASE_IMAGE_NAME):latest \
		-f Dockerfile -t $(IMAGE):latest -t $(IMAGE):$(VER) --target production .

build: docker

build-base: pdfcpu
	docker build --pull --platform=$(PLATFORM) $(BASE_BUILD_ARGS) \
		-f Dockerfile.base -t $(BASE_IMAGE_NAME):latest -t $(BASE_IMAGE_NAME):$(VER) .

build-base-multiarch: pdfcpu-amd64 pdfcpu-arm64
	docker buildx build --pull --platform=linux/amd64,linux/arm64 \
		--builder $(BUILDER) $(BASE_BUILD_ARGS) \
		-f Dockerfile.base -t $(BASE_IMAGE_NAME):latest -t $(BASE_IMAGE_NAME):$(VER) \
		--load .

setup-multiarch:
	docker run --privileged --rm tonistiigi/binfmt --install all
	docker buildx create --use --name $(BUILDER) || docker buildx use $(BUILDER)
	docker buildx inspect $(BUILDER) --bootstrap

build-multiarch: pdfcpu-amd64 pdfcpu-arm64
	docker buildx build --pull --platform=linux/amd64,linux/arm64 \
		--builder $(BUILDER) $(BUILD_ARGS) \
		-f Dockerfile -t $(IMAGE):latest -t $(IMAGE):$(VER) \
		--target production --load .

push:
	docker push $(IMAGE):latest
	docker push $(IMAGE):$(VER)

push-base:
	docker push $(BASE_IMAGE_NAME):latest
	docker push $(BASE_IMAGE_NAME):$(VER)

serve: web
	python -m backend serve --host 127.0.0.1 --port 8080 --data-dir ./data

clean:
	rm -rf web/dist
