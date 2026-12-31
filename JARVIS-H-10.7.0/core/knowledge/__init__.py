from .vault import KnowledgeVault, KnowledgeError
__all__ = ["KnowledgeVault", "KnowledgeError"]

# v61: datasets.py (base local de conocimiento verificable) vive como
# submódulo de este paquete y se importa con `from core.knowledge import datasets`.
