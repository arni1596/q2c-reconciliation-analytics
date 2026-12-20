---
title: Exception
---

Synthetic enterprise data. Illustrative drill-down for one quote-to-cash exception. Posted history is unchanged.

```sql exception
select
  exception_id,
  order_id,
  rule,
  issue,
  certainty,
  severity,
  exposure,
  disposition
from q2c.exceptions
where exception_id = '${params.exception_id}'
```

<BigValue data={exception} value=exposure fmt=usd2 title="Exposure"/>
<BigValue data={exception} value=order_id fmt=num0 title="Order"/>

<DataTable data={exception}>
  <Column id=exception_id title="Exception"/>
  <Column id=rule title="Rule"/>
  <Column id=issue title="Finding"/>
  <Column id=certainty title="Certainty"/>
  <Column id=severity title="Severity"/>
  <Column id=exposure title="Exposure" fmt=usd2/>
  <Column id=disposition title="Disposition"/>
</DataTable>

[Back to the reconciliation model](/)
