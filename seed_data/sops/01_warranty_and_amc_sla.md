# SOP-01: Warranty and AMC Coverage, SLA Targets

## Coverage order
Check coverage in this order and use the first one that applies:
1. **Warranty**: the asset's warranty end date is today or later.
2. **AMC Gold / AMC Silver**: the site has an Annual Maintenance Contract (AMC) that has not expired.
3. **Chargeable**: no warranty and no valid AMC. The customer pays for the visit and parts.

## SLA response targets (hours)
| Severity | Warranty | AMC Gold | AMC Silver | Chargeable |
|----------|----------|----------|------------|------------|
| Critical | 8        | 4        | 8          | 24         |
| High     | 24       | 8        | 24         | 48         |
| Normal   | 48       | 24       | 48         | 72         |

The ticket due time is the creation time plus the SLA hours.

## Warranty claims
A warranty claim ticket may only be raised when the asset is under warranty on the day of the claim.
If the warranty has expired, raise a normal service ticket instead and mark it as AMC or chargeable.
