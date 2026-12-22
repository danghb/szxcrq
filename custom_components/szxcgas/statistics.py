"""Import daily gas usage into Recorder for the Energy dashboard."""
from homeassistant.components.recorder.models import StatisticMetaData
from homeassistant.components.recorder.statistics import async_add_external_statistics
from homeassistant.helpers.storage import Store
from homeassistant.util.unit_conversion import VolumeConverter

from .energy import merge_records, statistics_rows


def statistic_id(entry_id):
    return f"szxcgas:{entry_id.lower()}_gas_usage"


class EnergyStatistics:
    def __init__(self, hass, entry):
        self.hass = hass
        self.entry = entry
        self.store = Store(hass, 1, f"szxcgas.{entry.entry_id}.daily_usage")
        self.records = None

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
        metadata = {
            "source": "szxcgas",
            "statistic_id": statistic_id(self.entry.entry_id),
            "name": f"相城燃气用气量 {self.entry.entry_id[-6:]}",
            "unit_of_measurement": "m³",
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
            metadata["unit_class"] = VolumeConverter.UNIT_CLASS
        async_add_external_statistics(self.hass, metadata, rows)
