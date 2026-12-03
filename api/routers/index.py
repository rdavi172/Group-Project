from . import (customers, menu, order_details, order_promo, order_reports, orders, payments,
               promotions, recipes, resources, review, sandwiches)


# =====================================================================
# PRESENTATION SECTION [AJ - App Wiring]: Router Registration Order
# Talking point: order_reports is included before orders so static paths
# (/orders/revenue/daily and /orders/range) match before /{item_id}.
# =====================================================================
def load_routes(app):
    app.include_router(order_reports.router)
    app.include_router(order_promo.router)
    app.include_router(orders.router)
    app.include_router(order_details.router)
    app.include_router(review.staff_router)
    app.include_router(review.router)
    app.include_router(sandwiches.router)
    app.include_router(payments.router)
    app.include_router(promotions.router)
    app.include_router(menu.router)
    app.include_router(customers.router)
    app.include_router(resources.router)
    app.include_router(recipes.router)