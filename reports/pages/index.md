---
title: Quote-to-cash exception ledger
---

Synthetic records. This page reviews a generated invoice batch. Flagged exposure is the amount under review. It is not a confirmed cash loss, and one invoice can appear under more than one rule.

```sql summary
select
  source,
  transaction_count,
  posted_gross,
  posted_credits,
  posted_net,
  finding_count,
  confirmed_exposure,
  potential_exposure
from q2c.reconciliation
```

```sql rules
select distinct rule as exception_type
from q2c.exceptions
order by 1
```

```sql findings
select
  exception_id,
  '/exceptions/' || exception_id as exception_link,
  invoice_id,
  order_id,
  rule as exception_type,
  certainty,
  exposure,
  disposition as status
from q2c.exceptions
where '${inputs.rule.value}' in ('%', '', 'undefined')
   or rule = '${inputs.rule.value}'
order by exception_id
```

```sql exposure_by_rule
select
  rule,
  sum(exposure) as exposure
from q2c.exceptions
where '${inputs.rule.value}' in ('%', '', 'undefined')
   or rule = '${inputs.rule.value}'
group by rule
order by rule
```

<BigValue data={summary} value=posted_gross fmt=usd2 title="Posted gross"/>
<BigValue data={summary} value=posted_net fmt=usd2 title="Posted net"/>
<BigValue data={summary} value=confirmed_exposure fmt=usd2 title="Confirmed review exposure"/>
<BigValue data={summary} value=potential_exposure fmt=usd2 title="Potential review exposure"/>
<BigValue data={summary} value=finding_count fmt=num0 title="Findings"/>

Posted net is posted gross minus credits. There is no separate cash ledger in this batch, so the page does not report cash leakage. The totals above describe the whole batch. The filter changes the chart and the table. Missing purchase orders and non-USD invoices are potential findings.

<Dropdown data={rules} name=rule value=exception_type title="Exception type">
  <DropdownOption value="%" valueLabel="All exception types"/>
</Dropdown>

<BarChart
  data={exposure_by_rule}
  title="Review exposure by rule"
  x=rule
  y=exposure
  yFmt=usd0
  swapXY=true
  rightPadding=28
/>

<div style="position:absolute;left:-10000px;width:1px;height:1px;overflow:hidden;">
{#each findings as row}
<a href="/exceptions/{row.exception_id}">{row.exception_id}</a>
{/each}
</div>

<DataTable data={findings} search=true rows=15 compact=true link=exception_link>
  <Column id=exception_id title="Exception ID"/>
  <Column id=invoice_id title="Invoice"/>
  <Column id=exception_type title="Rule"/>
  <Column id=certainty title="Certainty"/>
  <Column id=exposure title="Exposure ($)" fmt=usd2/>
  <Column id=status title="Status"/>
</DataTable>
