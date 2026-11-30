# Entity Relationship Diagram

```mermaid
erDiagram
    CustomUser ||--o| VendorProfile : owns
    CustomUser ||--o{ Cart : has
    CustomUser ||--o{ Order : places
    CustomUser ||--o{ ProductReview : writes
    CustomUser ||--o{ AuditLog : generates
    CustomUser ||--o{ Notification : receives

    VendorProfile ||--o{ Product : lists
    VendorProfile ||--o{ VendorOrder : fulfils

    Category ||--o{ Product : classifies

    Product ||--|| Inventory : tracks
    Product ||--o{ ProductReview : receives
    Product ||--o{ CartItem : contains
    Product ||--o{ OrderItem : ordered_as
    Product ||--o{ StockMovement : moves

    Cart ||--o{ CartItem : contains

    Order ||--o{ VendorOrder : groups
    Order ||--|| Payment : paid_by
    Order ||--o{ StockMovement : records

    VendorOrder ||--o{ OrderItem : contains
    VendorOrder ||--o{ StockMovement : records
```
