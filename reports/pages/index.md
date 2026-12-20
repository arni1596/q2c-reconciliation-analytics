---
title: Synthetic Enterprise Data · Illustrative Q2C Reconciliation Model
---

Synthetic enterprise data. This illustrative quote-to-cash model uses a fictional 13-order study. Posted invoices and credits stay unchanged.

```sql summary
select
  source,
  posted_gross,
  posted_credits,
  posted_net,
  quote_input,
  quote_matched,
  quote_variance,
  quote_zero,
  quote_unresolved,
  leakage,
  finding_count,
  confirmed_exposure
from q2c.reconciliation
```

```sql rules
select distinct rule
from q2c.exceptions
order by rule
```

```sql findings
select
  exception_id,
  '/exceptions/' || exception_id as exception_link,
  order_id,
  rule,
  issue,
  certainty,
  severity,
  exposure,
  disposition
from q2c.exceptions
where rule like '${inputs.rule.value}'
order by rule, order_id
```

```sql exposure_by_rule
select
  rule,
  sum(exposure) as exposure
from q2c.exceptions
where exposure is not null
  and rule like '${inputs.rule.value}'
group by rule
order by rule
```

<BigValue data={summary} value=posted_net fmt=usd2 title="Posted net"/>
<BigValue data={summary} value=posted_gross fmt=usd2 title="Posted gross"/>
<BigValue data={summary} value=confirmed_exposure fmt=usd2 title="Confirmed exposure"/>
<BigValue data={summary} value=finding_count fmt=num0 title="Study findings"/>

Posted gross of $320.00 less $100.00 of credits reconciles to $220.00 net. Confirmed discrepancies total $77.00. Quote amounts partition into matched, variance, zero-dollar, and unresolved buckets with no leakage.

<Dropdown data={rules} name=rule value=rule title="Exception type">
  <DropdownOption value="%" valueLabel="All exception types"/>
</Dropdown>

<BarChart
  data={exposure_by_rule}
  title="Exposure by exception type"
  x=rule
  y=exposure
/>

<DataTable data={findings} search=true rows=12 link=exception_link showLinkCol=true>
  <Column id=exception_id title="Exception"/>
  <Column id=order_id title="Order"/>
  <Column id=rule title="Rule"/>
  <Column id=issue title="Finding"/>
  <Column id=certainty title="Certainty"/>
  <Column id=severity title="Severity"/>
  <Column id=exposure title="Exposure" fmt=usd2/>
  <Column id=disposition title="Disposition"/>
</DataTable>
