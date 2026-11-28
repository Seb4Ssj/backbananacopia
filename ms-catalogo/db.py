import os
import certifi
from django.conf import settings
from pymongo import MongoClient

_client = None

def get_client() -> MongoClient:
    """
    Retorna una instancia singleton de MongoClient conectada a MongoDB Atlas / Local.
    """
    global _client
    if _client is None:
        mongo_uri = getattr(settings, 'MONGO_URI', None) or os.getenv('MONGO_URI', 'mongodb://localhost:27017')
        if '+srv' in mongo_uri or 'mongodb.net' in mongo_uri:
            _client = MongoClient(mongo_uri, tlsCAFile=certifi.where())
        else:
            _client = MongoClient(mongo_uri)
    return _client

def get_db():
    """
    Retorna la base de datos de catálogo (por defecto 'bananascript_catalogo').
    """
    client = get_client()
    db_name = getattr(settings, 'MONGO_DB_NAME', None) or os.getenv('MONGO_DB_NAME', 'bananascript_catalogo')
    return client[db_name]

def get_collection(name: str):
    """
    Retorna la colección solicitada dentro de la base de datos de catálogo.
    """
    return get_db()[name]
