"""Integration test using temporary tables scoped to a test connection."""
import os
import unittest
import psycopg
from tools.reports.top_five_report import report


@unittest.skipUnless(os.getenv('TEST_DATABASE_URL'),'set a test database')
class ReportTests(unittest.TestCase):
    def test_original_only(self):
        with psycopg.connect(os.environ['TEST_DATABASE_URL']) as db:
            db.execute("""create temp table profiles(id text, username text, email text, current_response int,
                       comparison_since timestamptz)""")
            db.execute("insert into profiles values ('u','name','test@example.invalid',1,null)")
            db.execute("create temp table survey_responses(id int,visitor_id text,created_at timestamptz)")
            db.execute("insert into survey_responses values (1,'u',now()),(2,'u',now())")
            db.execute("create temp table pilot_members(profile_id text,team bool,expires timestamptz)")
            db.execute("""create temp table suggestions(response_id int, product_id int,
                       created_at int, shown_rank int, model_version text,state text,predicted_rating real)""")
            db.execute("""create temp table product_ratings(response_id int, product_id int,
                       created_at int,model_version text,smelled bool,stars real)""")
            db.execute("""insert into suggestions select 1,i,1,i,'test',
                    case when i=2 then 'swapped' else 'current' end,4 from generate_series(1,5) i""")
            db.execute("""insert into suggestions values (1,6,2,2,'test','current',5),
                       (1,7,3,6,'test','current',5),(2,8,1,1,'test','current',5)""")
            db.execute("""insert into product_ratings values (1,1,2,'test',true,4.5),
                       (1,3,2,'test',false,1),(1,4,0,'test',true,1),(1,6,3,'test',true,1)""")
            full,*ranks=report(db)
            self.assertEqual((full['offered'],full['rated'],full['swapped']),(5,1,1))
            self.assertEqual((full['coverage'],full['liked_among_rated'],full['mean_absolute_error']),(.2,1,.5))
            self.assertIsNone(ranks[1]['mean_stars'])
            db.execute("update profiles set comparison_since='infinity'")
            self.assertEqual(report(db), [])
            db.execute("update profiles set comparison_since=now()+interval '1 second'")
            self.assertEqual(report(db), [])
