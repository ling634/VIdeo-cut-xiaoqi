import copy, unittest
from retention_metrics import compare, metrics


class MetricsTests(unittest.TestCase):
    def data(self):
        row=dict(plays=1000,retentionBeforeEnd=.8,retentionAfter3s=.4,completionRate=.3,
             averageWatchSeconds=15,followersGained=2,saves=5,learningComments=3)
        notes=[]
        for i in range(3):
            for variant in ('A','B'):
                r=copy.deepcopy(row)
                if variant=='B':r.update(retentionAfter3s=.5,followersGained=3)
                notes.append(dict(slot=str(len(notes)+1),pair=i,variant=variant,noteId=str(len(notes)+1),measurements={'24h':r}))
        return dict(notes=notes)

    def test_conditional_survival_and_normalized_followers(self):
        result=metrics(self.data()['notes'][0]['measurements']['24h'])
        self.assertEqual(result['entrySurvival'],.5);self.assertEqual(result['followersGainedPer1000'],2)

    def test_missing_data_is_not_zero(self):
        data=self.data();data['notes'][0]['measurements']['24h']=None
        self.assertEqual(compare(data,'24h')['status'],'pending_data')

    def test_zero_denominator_cannot_choose_winner(self):
        data=self.data();data['notes'][0]['measurements']['24h']['plays']=0
        self.assertEqual(compare(data,'24h')['status'],'pending_data')

    def test_partial_measurement_with_nulls_stays_pending(self):
        data=self.data();data['notes'][0]['measurements']['24h']['followersGained']=None
        self.assertEqual(compare(data,'24h')['status'],'pending_data')

    def test_window_is_not_substituted(self):
        self.assertEqual(compare(self.data(),'7d')['status'],'pending_data')

    def test_improvement_only_requests_replication(self):
        result=compare(self.data(),'24h')
        self.assertEqual(result['entryWinner'],'B');self.assertEqual(result['decision'],'repeat_six_before_adoption')

    def test_completion_gain_cannot_mask_watch_and_follow_loss(self):
        data=self.data()
        for note in data['notes']:
            if note['variant']=='B':note['measurements']['24h'].update(completionRate=.7,averageWatchSeconds=10,followersGained=1)
        self.assertEqual(compare(data,'24h')['decision'],'revise_or_collect_more')

    def test_invalid_rates_rejected(self):
        data=self.data();data['notes'][0]['measurements']['24h']['completionRate']=80
        with self.assertRaises(ValueError):compare(data,'24h')


if __name__=='__main__':unittest.main()
