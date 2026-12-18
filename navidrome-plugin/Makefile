# Nomarr Navidrome plugin: build, test, package.
#
#   make test
#   make package NOMARR_HOSTS="nomarr.example.org"            # one public host
#   make package NOMARR_HOSTS="nomarr 172.18.0.0/16" NAME=lan  # Docker name + its network
#
# NOMARR_HOSTS becomes the manifest's http.requiredHosts: the only hosts the
# plugin may call. Navidrome refuses private addresses unless an IP or CIDR is
# listed, so a LAN build lists the Docker network's subnet too.
# Output: dist/nomarr[-NAME].ndp (plugin.wasm + manifest.json).

.PHONY: build test package clean

GO          ?= go
export GOTOOLCHAIN ?= go1.25.5
SRC_DIR     := src
DIST_DIR    := dist
WASM_OUT    := $(DIST_DIR)/plugin.wasm
NAME        ?=
NDP_OUT     := $(DIST_DIR)/nomarr$(if $(NAME),-$(NAME)).ndp
STAGE       := $(DIST_DIR)/stage$(if $(NAME),-$(NAME))

build: | $(DIST_DIR)
	cd $(SRC_DIR) && GOOS=wasip1 GOARCH=wasm $(GO) build -trimpath -buildmode=c-shared -o ../$(WASM_OUT) .

test:
	cd $(SRC_DIR) && $(GO) vet . && GOOS=wasip1 GOARCH=wasm $(GO) vet . && $(GO) test -count=1 ./...

$(DIST_DIR):
	mkdir -p $(DIST_DIR)

package: test build
	@test -n "$(NOMARR_HOSTS)" || { echo 'NOMARR_HOSTS is required, e.g. make package NOMARR_HOSTS="nomarr.example.org"'; exit 1; }
	@case " $(NOMARR_HOSTS) " in *" * "*) echo 'NOMARR_HOSTS must not contain "*"'; exit 1;; esac
	rm -rf $(STAGE) && mkdir -p $(STAGE)
	jq --argjson hosts "$$(printf '%s\n' $(NOMARR_HOSTS) | jq -R . | jq -s .)" \
	   '.permissions.http.requiredHosts = $$hosts' manifest.json > $(STAGE)/manifest.json
	cp $(WASM_OUT) $(STAGE)/plugin.wasm
	rm -f $(NDP_OUT) && cd $(STAGE) && zip -X -q ../$(notdir $(NDP_OUT)) plugin.wasm manifest.json
	rm -rf $(STAGE)
	@echo "$(NDP_OUT): hosts $(NOMARR_HOSTS)"; sha256sum $(NDP_OUT)

clean:
	rm -rf $(DIST_DIR)
