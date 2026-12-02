# =====================================================================
# PRESENTATION SECTION [AJ - Database Models]: Model Loader
# Talking point: Imports SQLAlchemy models and creates tables in MySQL
# on startup so orders, reviews, promotions, and sandwiches are ready.
# =====================================================================
from . import orders, order_details, sandwiches, recipes, resources, reviews, promotion
from ..dependencies.database import engine
from ..dependencies.database import Base
from . import orders, order_details, customers, sandwiches, recipes, resources, reviews, promotion
from ..dependencies.database import engine
from ..dependencies.database import Base

def index():
    Base.metadata.create_all(engine)