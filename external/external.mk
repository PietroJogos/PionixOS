# Pionix OS external tree: no custom packages yet (0.0.1 Alpha).
# Future native Pionix packages will live in $(BR2_EXTERNAL_PIONIX_PATH)/package/*/
include $(sort $(wildcard $(BR2_EXTERNAL_PIONIX_PATH)/package/*/*.mk))
