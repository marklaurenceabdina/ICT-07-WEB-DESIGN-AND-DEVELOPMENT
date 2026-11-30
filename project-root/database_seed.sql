INSERT INTO app_category (name, slug, description) VALUES
('Electronics', 'electronics', 'Computers, components, and electronic devices'),
('Office Supplies', 'office-supplies', 'Stationery and office consumables'),
('Industrial', 'industrial', 'Tools, safety equipment, and industrial supplies'),
('Networking', 'networking', 'Routers, switches, cables, and network accessories'),
('Furniture', 'furniture', 'Desks, chairs, and workspace furniture')
ON DUPLICATE KEY UPDATE slug = VALUES(slug);

INSERT INTO app_notification (
    notification_type,
    title,
    message,
    related_url,
    is_read,
    created_at,
    read_at,
    recipient_id,
    related_order_id,
    related_product_id
)
SELECT
    'ORDER_STATUS',
    'Order #DEMO status',
    'Order #DEMO status changed to Shipped.',
    CASE WHEN o.id IS NULL THEN '/orders/' ELSE CONCAT('/orders/', o.id) END,
    0,
    NOW(),
    NULL,
    u.id,
    o.id,
    NULL
FROM app_customuser u
LEFT JOIN app_order o ON o.id = (SELECT id FROM app_order ORDER BY id DESC LIMIT 1)
WHERE u.username = 'customer'
  AND NOT EXISTS (
      SELECT 1
      FROM app_notification n
      WHERE n.recipient_id = u.id
        AND n.notification_type = 'ORDER_STATUS'
        AND n.title = 'Order #DEMO status'
  );

INSERT INTO app_notification (
    notification_type,
    title,
    message,
    related_url,
    is_read,
    created_at,
    read_at,
    recipient_id,
    related_order_id,
    related_product_id
)
SELECT
    'LOW_STOCK',
    CONCAT('Low stock: ', COALESCE(p.name, 'Sample product')),
    CONCAT(
        COALESCE(p.name, 'Sample product'),
        ' is low on stock: 2 on hand (reorder level 5).'
    ),
    '/vendor/products/',
    0,
    NOW(),
    NULL,
    u.id,
    NULL,
    p.id
FROM app_customuser u
LEFT JOIN app_vendorprofile vp ON vp.user_id = u.id
LEFT JOIN app_product p ON p.id = (
    SELECT id FROM app_product WHERE vendor_id = vp.id ORDER BY id LIMIT 1
)
WHERE u.username = 'vendor1'
  AND NOT EXISTS (
      SELECT 1
      FROM app_notification n
      WHERE n.recipient_id = u.id
        AND n.notification_type = 'LOW_STOCK'
        AND n.title = CONCAT('Low stock: ', COALESCE(p.name, 'Sample product'))
  );

INSERT INTO app_notification (
    notification_type,
    title,
    message,
    related_url,
    is_read,
    created_at,
    read_at,
    recipient_id,
    related_order_id,
    related_product_id
)
SELECT
    'ORDER_PLACED',
    'New order #DEMO',
    'New order #DEMO: 1 items',
    '/vendor/orders/',
    0,
    NOW(),
    NULL,
    u.id,
    o.id,
    NULL
FROM app_customuser u
LEFT JOIN app_order o ON o.id = (SELECT id FROM app_order ORDER BY id DESC LIMIT 1)
WHERE u.username = 'vendor2'
  AND NOT EXISTS (
      SELECT 1
      FROM app_notification n
      WHERE n.recipient_id = u.id
        AND n.notification_type = 'ORDER_PLACED'
        AND n.title = 'New order #DEMO'
  );
