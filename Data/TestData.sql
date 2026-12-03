-- =====================================================================
-- Demo seed data for the Sandwich Maker API
--
-- Run this AFTER the server has started once (startup creates the tables).
-- =====================================================================
USE sandwich_maker_api;

-- Start clean (order and payment ids restart at 1)
SET FOREIGN_KEY_CHECKS = 0;
TRUNCATE TABLE payments;
TRUNCATE TABLE reviews;
TRUNCATE TABLE order_details;
TRUNCATE TABLE orders;
TRUNCATE TABLE customers;
TRUNCATE TABLE promotions;
TRUNCATE TABLE recipes;
TRUNCATE TABLE resources;
TRUNCATE TABLE sandwiches;
SET FOREIGN_KEY_CHECKS = 1;


INSERT INTO sandwiches (id, sandwich_name, price, food_category) VALUES
  (1, 'BLT',             8.50, 'classic'),
  (2, 'Club',           10.25, 'classic'),
  (3, 'Turkey Melt',     9.75, 'hot'),
  (4, 'Grilled Cheese',  6.50, 'vegetarian'),
  (5, 'Veggie Wrap',     7.00, 'vegan');

INSERT INTO resources (id, ingredient, amount, unit) VALUES
  (1, 'Bread',    40, 'slices'),
  (2, 'Bacon',     6, 'strips'),
  (3, 'Lettuce',  30, 'leaves'),
  (4, 'Tomato',   25, 'slices'),
  (5, 'Turkey',   20, 'slices'),
  (6, 'Cheese',   30, 'slices'),
  (7, 'Tortilla', 10, 'wraps'),
  (8, 'Hummus',   12, 'scoops');

INSERT INTO recipes (sandwich_id, resource_id, amount) VALUES
  (1, 1, 2), (1, 2, 3), (1, 3, 1), (1, 4, 2),             -- BLT: 2 bread, 3 bacon, 1 lettuce, 2 tomato
  (2, 1, 3), (2, 2, 2), (2, 5, 2), (2, 3, 1), (2, 4, 1),  -- Club: 3 bread, 2 bacon, 2 turkey, 1 lettuce, 1 tomato
  (3, 1, 2), (3, 5, 3), (3, 6, 2),                        -- Turkey Melt: 2 bread, 3 turkey, 2 cheese
  (4, 1, 2), (4, 6, 3),                                   -- Grilled Cheese: 2 bread, 3 cheese
  (5, 7, 1), (5, 8, 1), (5, 3, 2), (5, 4, 2);             -- Veggie Wrap: 1 tortilla, 1 hummus, 2 lettuce, 2 tomato

SELECT id, sandwich_name, price, food_category FROM sandwiches;
SELECT id, ingredient, amount, unit FROM resources;
