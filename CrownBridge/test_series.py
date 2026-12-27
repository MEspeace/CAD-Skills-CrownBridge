"""Offline timing/receipt safety tests. Does not open a network listener."""
from unittest import TestCase,main
from unittest.mock import patch,Mock
from pathlib import Path
import bridge_series as series

class Checks(TestCase):
    def runner(self):
        a=series.Background(Path('.'),.3)
        a.epoch=4
        r=series.Timed(a,Path('.'))
        r.emit=Mock()
        r.call=Mock(return_value={'bodies':2,'tail':'保存成功','tree':series.PRE+['X'],'buttons':[]})
        r.history_check=Mock()
        return r
    @patch.object(series,'tools',return_value=[[20,'I']])
    @patch.object(series,'now',side_effect=[0,0,3,3.5])
    def test_stale_toast_requires_history(self,clock,tools):
        r=self.runner()
        r.persist()
        r.history_check.assert_called_once_with(['X'])
        self.assertEqual(r.emit.call_args.kwargs['method'],'history')
    @patch.object(series,'tools',return_value=[[20,'I']])
    @patch.object(series,'now',side_effect=[0,0,3])
    def test_new_epoch_even_if_toast_has_gone(self,clock,tools):
        r=self.runner()
        s=r.call.return_value
        def state(*ops):
            if ops:r.con.epoch+=1
            return dict(s,tail='')
        r.call.side_effect=state
        r.persist()
        r.history_check.assert_not_called()
        self.assertEqual(r.emit.call_args.kwargs['method'],'new_ack')
    @patch.object(series,'tools',return_value=[[20,'I']])
    @patch.object(series,'now',side_effect=[0,0,4])
    def test_unconfirmed_history_never_marked_as_saved(self,clock,tools):
        r=self.runner()
        r.history_check.side_effect=RuntimeError('unconfirmed')
        with self.assertRaises(RuntimeError):r.persist()
        r.emit.assert_not_called()
    def test_visibility_stop(self):
        a=self.runner().con
        with self.assertRaises(ValueError):a.log(dict(visibility='visible',hasFocus=False))
    def test_recovery_does_not_repeat_an_ambiguous_write(self):
        a=self.runner().con
        with patch.object(series.Session,'call',side_effect=TimeoutError('unknown commit')) as send:
            with self.assertRaises(TimeoutError):a.send(series.c('#buttonConfirm'))
            self.assertEqual(send.call_count,1)
if __name__=='__main__':main()

