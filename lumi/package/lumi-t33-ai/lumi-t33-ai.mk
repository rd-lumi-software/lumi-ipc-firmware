LUMI_T33_AI_VERSION = 1
LUMI_T33_AI_SOURCE =
LUMI_T33_AI_DEPENDENCIES = lumi-t33-runtime
LUMI_T33_AI_LICENSE = Proprietary

define LUMI_T33_AI_INSTALL_TARGET_CMDS
	bash $(BR2_EXTERNAL_LUMI_PATH)/package/lumi-t33-ai/install.sh "$(LUMI_T33_AI_BUNDLE)" "$(TARGET_DIR)"
endef

$(eval $(generic-package))
