"""Import daily gas usage and tiered cost into Recorder for Energy."""
from homeassistant.components.recorder.models import StatisticMetaData
from homeassistant.components.recorder.statistics import async_add_external_statistics
from homeassistant.helpers.storage import Store
from homeassistant.util.unit_conversion import VolumeConverter

from .energy import cost_statistics_rows, merge_records, statistics_rows


def statistic_id(entry_id):
    return f"szxcgas:{entry_id.lower()}_gas_usage"


def cost_statistic_id(entry_id):
    return f"szxcgas:{entry_id.lower()}_gas_cost"


class EnergyStatistics:
    def __init__(self, hass, entry):
        self.hass = hass
        self.entry = entry
        self.store = Store(hass, 1, f"szxcgas.{entry.entry_id}.daily_usage")
        self.records = None

    def _metadata(self, stat_id, name, unit, unit_class):
        metadata = {
            "source": "szxcgas",
            "statistic_id": stat_id,
            "name": name,
            "unit_of_measurement": unit,
            "has_sum": True,
        }
        # New Recorder versions require mean_type and unit_class. Retain
        # compatibility with older releases supported by this integration.
        fields = StatisticMetaData.__annotations__
        if "mean_type" in fields:
            from homeassistant.components.recorder.models import StatisticMeanType

            metadata["mean_type"] = StatisticMeanType.NONE
        else:
            metadata["has_mean"] = False
        if "unit_class" in fields:
            metadata["unit_class"] = unit_class
        return metadata

    async def async_import(self, incoming, today):
        if self.records is None:
            self.records = await self.store.async_load() or {}
        merged = merge_records(self.records, incoming, today)
        if merged != self.records:
            # Persist the daily ledger before queueing Recorder work, so a restart
            # can safely rebuild the same sums and apply historical corrections.
            await self.store.async_save(merged)
            self.records = merged
        rows = statistics_rows(self.records)
        if not rows:
            return
        suffix = self.entry.entry_id[-6:]
        async_add_external_statistics(
            self.hass,
            self._metadata(statistic_id(self.entry.entry_id),
                           f"相城燃气用气量 {suffix}", "m³",
                           VolumeConverter.UNIT_CLASS),
            rows,
        )
        # Tiered cost as its own external statistic: the Energy dashboard
        # only offers total-cost tracking for external gas sources, so
        # without this series the cost would mirror the usage numbers.
        data = self.entry.data
        cost_rows = cost_statistics_rows(
            self.records,
            tier1_limit=data.get("tier1_limit", 400),
            tier2_limit=data.get("tier2_limit", 1000),
            tier1_price=data.get("tier1_price", 3.02),
            tier2_price=data.get("tier2_price", 3.62),
            tier3_price=data.get("tier3_price", 4.53),
        )
        async_add_external_statistics(
            self.hass,
            self._metadata(cost_statistic_id(self.entry.entry_id),
                           f"相城燃气费用 {suffix}", "CNY", None),
            cost_rows,
        )
