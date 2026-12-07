.PHONY: all web web-install docker build setup-multiarch build-multiarch push serve clean wheels wheels-force

VER := $(shell git branch --show-current | tr '/' '-')
ifeq ($(VER),)
VER := dev
endif

IMAGE ?= poxenstudio/pdftools
BUILDER := shukubuilder
ARCH := $(shell uname -m)
PLATFORM ?= linux/$(shell if [ "$(ARCH)" = "x86_64" ]; then echo "amd64"; elif [ "$(ARCH)" = "aarch64" ] || [ "$(ARCH)" = "arm64" ]; then echo "arm64"; else echo "amd64"; fi)
REGISTRY ?= docker.1ms.run
PACKAGES_DIR ?= packages
PIP_CACHE_DIR ?= $(CURDIR)/.cache/pip
WHEELS_IMAGE ?= $(REGISTRY)/python:3.12-slim-bookworm
PDFCPU_VERSION ?= v0.16.4
PDFCPU_BASE_URL ?=
PREFETCH_MODELS ?= 0
MODEL_MIRROR ?= modelscope
BUILD_COUNTRY ?= CN
BUILD_ARGS := --build-arg REGISTRY=$(REGISTRY) --build-arg BUILD_COUNTRY=$(BUILD_COUNTRY) --build-arg GIT_VERSION=$(VER) --build-arg PDFCPU_VERSION=$(PDFCPU_VERSION) --build-arg PDFCPU_BASE_URL=$(PDFCPU_BASE_URL) --build-arg PREFETCH_MODELS=$(PREFETCH_MODELS) --build-arg MODEL_MIRROR=$(MODEL_MIRROR)

all: docker

wheels: wheels-$(patsubst linux/%,%,$(PLATFORM))

wheels-arm64: $(PACKAGES_DIR)/arm64/.wheels-complete
wheels-amd64: $(PACKAGES_DIR)/amd64/.wheels-complete

wheels-force:
	rm -f $(PACKAGES_DIR)/*/*.whl $(PACKAGES_DIR)/*/.wheels-complete
	$(MAKE) wheels

$(PACKAGES_DIR)/arm64/.wheels-complete: requirements-docling.txt requirements-mineru.txt pyproject.toml README.md
	$(call download_wheels,arm64,linux/arm64)
	@touch $@

$(PACKAGES_DIR)/amd64/.wheels-complete: requirements-docling.txt requirements-mineru.txt pyproject.toml README.md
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
		&& pip download --find-links=/wheels --dest /wheels --only-binary=:all: .'
endef

web-install:
	cd web && npm ci

web: web-install
	cd web && npm run build

docker:
	docker build --pull --platform=$(PLATFORM) $(BUILD_ARGS) -f Dockerfile -t $(IMAGE):latest -t $(IMAGE):$(VER) --target production .

build: docker

setup-multiarch:
	docker run --privileged --rm tonistiigi/binfmt --install all
	docker buildx create --use --name $(BUILDER) || docker buildx use $(BUILDER)
	docker buildx inspect $(BUILDER) --bootstrap

build-multiarch:
	docker buildx build --pull --platform=linux/amd64,linux/arm64 \
		--builder $(BUILDER) $(BUILD_ARGS) \
		-f Dockerfile -t $(IMAGE):latest -t $(IMAGE):$(VER) \
		--target production --push .

push:
	docker push $(IMAGE):latest
	docker push $(IMAGE):$(VER)

serve: web
	python -m backend serve --host 127.0.0.1 --port 8080 --data-dir ./data

clean:
	rm -rf web/dist
