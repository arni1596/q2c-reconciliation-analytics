---
title: Exception
---

```sql exception_detail
select
  exception_id,
  invoice_id,
  order_id,
  rule,
  issue,
  certainty,
  exposure,
  disposition
from q2c.exceptions
where exception_id = '${params.exception_id}'
```

{#if exception_detail.length === 0}

Exception ID not found. Return to the [quote-to-cash ledger](/).

{:else}

Synthetic record. This finding is review exposure on one invoice.

<BigValue data={exception_detail} value=exposure fmt=usd2 title="Exposure"/>

<DataTable data={exception_detail} compact=true>
  <Column id=exception_id title="Exception ID"/>
  <Column id=invoice_id title="Invoice"/>
  <Column id=rule title="Rule"/>
  <Column id=certainty title="Certainty"/>
  <Column id=exposure title="Exposure ($)" fmt=usd2/>
  <Column id=issue title="Finding"/>
</DataTable>

[Back to the quote-to-cash ledger](/)

{/if}
