# Pionix OS external tree: custom packages in package/ (see Config.in).
# Future native Pionix packages will live in $(BR2_EXTERNAL_PIONIX_PATH)/package/*/
include $(sort $(wildcard $(BR2_EXTERNAL_PIONIX_PATH)/package/*/*.mk))
