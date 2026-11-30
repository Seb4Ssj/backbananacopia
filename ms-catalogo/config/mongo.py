from functools import lru_cache

from django.conf import settings
from pymongo import MongoClient


@lru_cache(maxsize=1)
def get_mongo_database():
    client = MongoClient(settings.MONGO_URI)
    return client[settings.MONGO_DB_NAME]
