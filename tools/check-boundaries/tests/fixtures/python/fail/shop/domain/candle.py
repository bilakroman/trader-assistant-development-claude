"""Candle."""

import json

from confluent_kafka import Producer
from .. import adapters
from ..adapters import kafka
from shop.adapters.kafka import KAFKA
