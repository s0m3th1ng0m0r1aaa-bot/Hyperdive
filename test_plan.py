import subprocess,sys,time,unittest
from pathlib import Path
from unittest.mock import patch
from bridge import prepare
from mock_server import synthetic
import chatgpt_plan as plan

class PlanTests(unittest.TestCase):
    def test_no_fallback(self):
        for status in (b'Logged in using an API key',b'Not logged in'):
            with patch.object(plan,'invoke',return_value=subprocess.CompletedProcess([],0,b'',status)) as runner:
                with self.assertRaises(plan.PlanError):
                    plan.ChatGPTPlan().send(prepare(synthetic(),None),self.fail)
                self.assertEqual(runner.call_count,1)
                self.assertEqual(runner.call_args.args[0],['login','status'])

    def test_only_selected_frame(self):
        paths=[]
        def fake(args,d,timeout):
            if args[0]=='login':return subprocess.CompletedProcess(args,0,b'',b'Logged in using ChatGPT')
            self.assertEqual(args[args.index('--model')+1],'gpt-6.1-terra')
            self.assertIn('--ephemeral',args)
            self.assertIn('--no-subagents',args)
            self.assertIn('read-only',args)
            self.assertIn('forced_login_method="chatgpt"',args)
            self.assertIn('--ignore-user-config',args)
            img=Path(args[args.index('--image')+1])
            self.assertEqual(prepare(img.read_bytes(),None).size,(40,30))
            paths.append(img)
            Path(args[args.index('--output-last-message')+1]).write_text('ok',encoding='utf8')
            return subprocess.CompletedProcess(args,0,b'',b'')
        values=[]
        with patch.object(plan,'invoke',side_effect=fake):
            plan.ChatGPTPlan().send(prepare(synthetic(),(10,20,40,30)),values.append)
        self.assertEqual(values,['ok'])
        self.assertFalse(paths[0].parent.exists())

    def test_login_explicit(self):
        with patch.object(plan,'connected',side_effect=[False,True]), patch.object(plan,'invoke',return_value=subprocess.CompletedProcess([],0)) as cmd:
            self.assertTrue(plan.sign_in())
            self.assertEqual(cmd.call_args.args[0],['login'])

    def test_conflicts(self):
        for options in [['--stdin'],['--frames','unused.frames'],['--image','unused.png','--openai'],['--demo','--ollama','11434']]:
            r=subprocess.run([sys.executable,str(Path(__file__).with_name('bridge.py')),'--chatgpt',*options],capture_output=True,timeout=8)
            self.assertEqual(r.returncode,2)
            self.assertIn(b'Use --chatgpt',r.stderr)

    @unittest.skipUnless(sys.platform=='win32','Windows desktop')
    def test_window(self):
        import painel_classico as painel
        root=painel.tk.Tk()
        root.withdraw()
        def wait(panel):
            end=time.monotonic()+4
            while panel.busy and time.monotonic()<end:
                root.update()
                time.sleep(.01)
            self.assertFalse(panel.busy)
        try:
            with patch.object(painel,'connected',return_value=False),patch.object(painel,'sign_in',return_value=True),patch.object(painel.ChatGPTPlan,'send',side_effect=lambda im,emit:emit('ok')) as send:
                p=painel.Panel(root)
                wait(p)
                self.assertEqual(p.send['state'],'disabled')
                p.auth.invoke()
                wait(p)
                self.assertEqual(p.send['state'],'normal')
                self.assertFalse(send.called)
                p.send.invoke()
                wait(p)
                self.assertEqual(p.result.get('1.0','end').strip(),'ok')
                self.assertEqual(send.call_count,1)
        finally:root.destroy()
if __name__=='__main__':unittest.main(verbosity=2)

