# Data model and temporal authority

![Data model and temporal authority. The text below describes the same evidence.](../assets/temporal.svg)

Campaign briefs provide shared client context. Requests identify the objective, budget and deadline. The case-scope record binds audience, geography, channel and eligibility. Ads and scopes join through delivery. Outcome reports, secondary reports and video segments attach to deliveries. Ad limits tie an ad to a scope, while comparison rows associate assignment arms with observed deliveries.

![Request and scope, ad variant, delivery, outcome, secondary, segment, limit and comparison relationships.](../assets/data-model.svg)

Reports must be visible by the as-of cutoff. A newer visible report can supersede an older report for the same measurement. Clearance must be both reported and effective for the relevant action. Future financial terms can price a future booking while historical unit economics stay unavailable. An unresolved numerator is null even when its denominator is known. Confirmed zero is numeric. The implementation uses logical joins across separate SQLite files.

The following schema inventory was extracted from the original database catalogs. It contains table definitions only.

## ab_tests.sqlite / ab_tests

```sql
CREATE TABLE "ab_tests" (
        comparison_id TEXT NOT NULL,
        arm_id TEXT NOT NULL,
        delivery_id TEXT NOT NULL,
        assignment_method TEXT NOT NULL,
        changed_element TEXT NOT NULL,
        held_fixed TEXT NOT NULL,
        reported_on TEXT NOT NULL,
        PRIMARY KEY (comparison_id,arm_id,delivery_id)
    );
```

## ad_limits.sqlite / ad_limits

```sql
CREATE TABLE ad_limits (
        limit_id TEXT PRIMARY KEY NOT NULL,
        scope_id TEXT NOT NULL,
        ad_id TEXT NOT NULL,
        max_spend_usd REAL CHECK (max_spend_usd >= 0),
        remaining_capacity INTEGER CHECK (remaining_capacity >= 0),
        effective_on TEXT NOT NULL,
        reported_on TEXT NOT NULL,
        reason TEXT NOT NULL,
        CHECK (max_spend_usd IS NOT NULL OR remaining_capacity IS NOT NULL)
    );
```

## ads.sqlite / ads

```sql
CREATE TABLE "ads" (
            ad_id TEXT PRIMARY KEY NOT NULL,
            campaign_id TEXT NOT NULL,
            ad_copy TEXT,
            cta TEXT,
            media_path TEXT NOT NULL DEFAULT '',
            ad_source TEXT NOT NULL CHECK (ad_source IN ('campaign','peer')),
            brand TEXT NOT NULL,
            UNIQUE (campaign_id, ad_id)
        );
```

## case_scopes.sqlite / case_scopes

```sql
CREATE TABLE case_scopes (
        scope_id TEXT PRIMARY KEY NOT NULL,
        case_id TEXT,
        country TEXT NOT NULL,
        region TEXT,
        audience TEXT NOT NULL,
        platform TEXT NOT NULL,
        channel TEXT NOT NULL,
        device TEXT,
        os TEXT,
        language TEXT,
        age_band TEXT,
        eligible INTEGER CHECK (eligible IN (0,1)),
        max_spend_usd REAL CHECK (max_spend_usd >= 0),
        CHECK (case_id IS NOT NULL AND eligible IS NOT NULL
            OR case_id IS NULL AND eligible IS NULL AND max_spend_usd IS NULL)
    );
```

## delivery_report.sqlite / delivery_report

```sql
CREATE TABLE delivery_report (
        delivery_id TEXT PRIMARY KEY NOT NULL,
        scope_id TEXT NOT NULL,
        delivery_date TEXT NOT NULL,
        impressions INTEGER NOT NULL CHECK (impressions >= 0),
        clicks INTEGER NOT NULL CHECK (clicks >= 0),
        interactions INTEGER CHECK (interactions >= 0),
        video_starts INTEGER CHECK (video_starts >= 0),
        spend_usd REAL NOT NULL CHECK (spend_usd >= 0),
        ad_id TEXT NOT NULL
    );
```

## outcome_reports.sqlite / outcome_reports

```sql
CREATE TABLE outcome_reports (
        report_id TEXT PRIMARY KEY NOT NULL,
        delivery_id TEXT NOT NULL,
        event TEXT NOT NULL,
        stage TEXT NOT NULL CHECK (stage IN ('funnel','outcome')),
        count INTEGER CHECK (count >= 0),
        reported_on TEXT NOT NULL,
        settles_on TEXT,
        measurement_definition TEXT,
        CHECK (settles_on IS NULL OR (count IS NULL AND settles_on >= reported_on)),
        UNIQUE (delivery_id,event,reported_on)
    );
```

## secondary_reports.sqlite / secondary_reports

```sql
CREATE TABLE secondary_reports (
        report_id TEXT PRIMARY KEY NOT NULL,
        delivery_id TEXT NOT NULL,
        metric TEXT NOT NULL,
        numerator INTEGER CHECK (numerator BETWEEN 0 AND denominator),
        denominator INTEGER CHECK (denominator >= 0),
        window_days INTEGER NOT NULL CHECK (window_days >= 0),
        reported_on TEXT NOT NULL,
        settles_on TEXT,
        CHECK (numerator IS NULL OR denominator IS NOT NULL),
        CHECK (settles_on IS NULL OR (numerator IS NULL AND settles_on >= reported_on)),
        UNIQUE (delivery_id,metric,reported_on)
    );
```

## video_segment_metrics.sqlite / video_segment_metrics

```sql
CREATE TABLE video_segment_metrics (
        segment_report_id TEXT PRIMARY KEY NOT NULL,
        delivery_id TEXT NOT NULL,
        segment_start_ms INTEGER NOT NULL CHECK (segment_start_ms >= 0),
        segment_end_ms INTEGER NOT NULL CHECK (segment_end_ms > segment_start_ms),
        playbacks_at_start INTEGER NOT NULL CHECK (playbacks_at_start >= 0),
        playbacks_at_end INTEGER NOT NULL CHECK (playbacks_at_end BETWEEN 0 AND playbacks_at_start),
        cta_clicks INTEGER CHECK (cta_clicks >= 0),
        reported_on TEXT NOT NULL
    );
```
