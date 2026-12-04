# Daily Brief retention

A saved brief is available for 168 hours from its UTC creation timestamp. At
exactly 168 hours the history list omits it, and direct history and cached
audio endpoints return 404. Toronto local time still determines the
preparation day and notification schedule. Daylight-saving changes do not
affect the retention window.

New DynamoDB brief rows carry the numeric `brief_expires_at` timestamp, rounded
up to the next epoch second when necessary. Application checks hide expired
briefs while DynamoDB TTL runs asynchronously. The same checks apply to legacy
briefs that have a creation time but no TTL attribute. The SQLite backend
filters history and audio access by the same cutoff. Only saved brief rows
receive the TTL attribute. Preferences, subscriptions, proposals, constraints,
auth configuration and delivery receipts are permanent under this policy.

## Cached audio

The existing prepare path attempts cache cleanup even with synthesis off.
Previously R2 cleanup only used the object's modification time. Refreshing an
old recording could therefore extend its storage life. Cleanup now uses the
creation timestamp encoded in a DynamoDB brief's cache folder. Legacy numeric
folders use object age. Cleanup requires a nonempty configured prefix and
recognizes only generated manifests and chunk names. The audio endpoints
enforce the parent brief cutoff independently of object deletion. The service
worker excludes these routes, and new saved history and audio responses use
`Cache-Control: private, no-store`.

Keep the existing audio retention parameter at seven days. During a separately
authorized release, confirm whether the existing R2 bucket already has a
seven-day object expiration rule scoped to the exact, dedicated cache prefix,
including the trailing slash. An existing scoped rule is a backstop for
orphaned objects and skipped runs. Resolve a missing or broader rule through
separate approval on the same bucket, after confirming the prefix contains
only brief audio. R2 lifecycle timing uses object age and asynchronous
processing. It does not decide API access. [R2 object lifecycles](https://developers.cloudflare.com/r2/buckets/object-lifecycles/)

## Deployment review for issue #16

Ship this follow-up separately from the qualified deterministic release. Build
and qualify a new artifact only for this follow-up. In the proposed change
set, confirm the existing table stays in place with its existing keys and
1 RCU/1 WCU. The only table property change should enable
`TimeToLiveSpecification` for `brief_expires_at`. Reject a deletion or
replacement, or changes to schedules, authentication, state bindings or
delivery configuration. If a rollback is needed, account for asynchronous TTL
processing and records already expired. Turning off TTL or restoring earlier
code cannot recover deleted rows. [CloudFormation TTL specification](https://docs.aws.amazon.com/AWSCloudFormation/latest/TemplateReference/aws-properties-dynamodb-table-timetolivespecification.html)

## Historical remediation after separate approval

1. Fix one UTC cutoff for each run. Start with a dry run against only the
   existing table and application's partition. Query the `BRIEF#` key range
   with a projection of keys, record type, creation timestamp and TTL fields.
   Read at most 25 evaluated rows per page and four pages per invocation. Keep
   the pagination cursor in the operator's private session. Report only
   aggregate examined, eligible, already marked, malformed and skipped counts.
2. Count an item as eligible only when its key and type both identify a brief,
   its creation timestamp is valid and at or before the fixed cutoff, and
   `brief_expires_at` is absent. Review the aggregate before authorizing any
   writes. Skip ambiguous records, permanent records and records with existing
   TTL metadata. Keep payloads and identifiers out of reports and logs.
3. For approved candidates, conditionally set the TTL to the creation
   timestamp plus 168 hours, rounded up as for new briefs. Require the item to
   still exist with the same type and timestamp and no TTL attribute. Cap
   each write batch at 25 items, pace at about one write per second, and stop
   on sustained throttling or unexpected condition failures. DynamoDB ignores
   TTL timestamps more than five years old. Skip those records and report
   their count for separate disposition. Resume with a private cursor and
   rerun safely by leaving already-marked items alone. [DynamoDB TTL](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/TTL.html)
4. In the dry run, plan corresponding cache prefixes before TTL can remove
   the matching rows. For each approved expired brief, list only its exact
   cache folder under the existing nonempty cache prefix. Review only
   aggregate manifest and chunk counts. If a separate deletion is authorized,
   process at most 25 recognized objects per batch with a private continuation
   token, leaving unrecognized keys alone. Stop on unexpected keys or errors.
   For orphaned legacy folders without a verified parent timestamp, rely on
   the approved scoped lifecycle rule or obtain a separate decision. An
   already-expired or missing object is a successful no-op.

No scans, updates, deletions, lifecycle edits or deployment were performed as
part of the implementation.
