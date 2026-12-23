"""Balance and dated daily usage; no invented cumulative meter reading."""
from homeassistant.components.sensor import SensorEntity, SensorDeviceClass, SensorStateClass
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.helpers.device_registry import DeviceInfo

from . import DOMAIN
from .statistics import cost_statistic_id, statistic_id

SENSORS = (
    ("balance", "燃气余额", "CNY", "mdi:account-cash"),
    ("latest_usage", "最新一日用气量", "m³", "mdi:fire"),
    ("yesterday_usage", "昨日用气量", "m³", "mdi:fire"),
    ("month_usage", "本月已记录用气量", "m³", "mdi:calendar-month"),
    ("annual_usage", "本年累计用气量", "m³", "mdi:counter"),
    ("annual_cost_estimate", "本年阶梯气费估算", "CNY", "mdi:currency-cny"),
    ("next_tier_remaining", "距下一档剩余用量", "m³", "mdi:stairs"),
    ("current_tier", "当前气价档位", None, "mdi:stairs"),
)


async def async_setup_entry(hass, entry, async_add_entities):
    coordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(GasSensor(coordinator, entry, *item) for item in SENSORS)


class GasSensor(CoordinatorEntity, SensorEntity):
    _attr_has_entity_name = True

    def __init__(self, coordinator, entry, key, name, unit, icon):
        super().__init__(coordinator)
        self.key = key
        self.entry_id = entry.entry_id
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        self._attr_name = name
        self._attr_native_unit_of_measurement = unit
        self._attr_icon = icon
        self._attr_state_class = SensorStateClass.MEASUREMENT
        if key == "current_tier":
            self._attr_state_class = None
        if key in ("balance", "annual_cost_estimate"):
            self._attr_device_class = SensorDeviceClass.MONETARY
            self._attr_state_class = None
        if key == "annual_usage":
            self._attr_state_class = SensorStateClass.TOTAL
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name="苏州相城燃气", manufacturer="苏州相城燃气",
        )

    @property
    def native_value(self):
        return self.coordinator.data.get(self.key)

    @property
    def extra_state_attributes(self):
        data = self.coordinator.data
        if self.key == "latest_usage":
            return {"数据日期": data["latest_date"], "逐日用量": data["records"],
                    "能源统计 ID": statistic_id(self.entry_id),
                    "能源费用统计 ID": cost_statistic_id(self.entry_id)}
        if self.key == "month_usage":
            return {"月份": data["month"], "已有记录天数": data["month_record_count"]}
        if self.key in ("annual_usage", "annual_cost_estimate", "current_tier", "next_tier_remaining"):
            return {
                "年度": data["year"], "当前档位": data["current_tier"],
                "距下一档剩余用量(m³)": data["next_tier_remaining"],
                "一档阈值(m³)": data["tier1_limit"], "二档阈值(m³)": data["tier2_limit"],
                "阶梯规则": "年累计分段计价；估算基于已返回的日用量记录",
            }
        return {}
