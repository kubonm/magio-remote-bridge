// The downloadable single exe: contains the whole app (app.zip), unpacks it to %TEMP% and starts it.
// The app then shows its own setup window (install / run without installing).
// Compiled by tools\make_exe.ps1 with the C# compiler that is part of Windows (C# 5).
using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.IO.Compression;
using System.Reflection;
using System.Threading;
using System.Windows.Forms;

[assembly: AssemblyTitle("Magio Remote Bridge")]
[assembly: AssemblyProduct("Magio Remote Bridge")]
[assembly: AssemblyCompany("kjubounmedia")]
[assembly: AssemblyCopyright("@COPYRIGHT@")]
[assembly: AssemblyVersion("@VERSION4@")]
[assembly: AssemblyInformationalVersion("@VERSION@")]

static class Launcher
{
    const string Title = "Magio Remote Bridge";
    const string Exe = @"MagioRemoteBridge\MagioRemoteBridge.exe";
    static readonly string Target = Path.Combine(Path.GetTempPath(), "MagioRemoteBridge-@VERSION@-@HASH@");

    static void Unpack(Action<int> progress)
    {
        string root = Path.GetFullPath(Target) + Path.DirectorySeparatorChar;
        using (Stream s = Assembly.GetExecutingAssembly().GetManifestResourceStream("app.zip"))
        using (ZipArchive zip = new ZipArchive(s, ZipArchiveMode.Read))
        {
            long total = 1, done = 0;
            foreach (ZipArchiveEntry e in zip.Entries) total += e.Length;
            foreach (ZipArchiveEntry e in zip.Entries)
            {
                string file = Path.GetFullPath(Path.Combine(root, e.FullName));
                if (!file.StartsWith(root, StringComparison.OrdinalIgnoreCase))
                    throw new InvalidDataException("Bad path: " + e.FullName);
                if (e.Name.Length == 0) { Directory.CreateDirectory(file); continue; }
                // already unpacked by an earlier start (and maybe running): keep it
                FileInfo old = new FileInfo(file);
                if (!old.Exists || old.Length != e.Length)
                {
                    Directory.CreateDirectory(Path.GetDirectoryName(file));
                    e.ExtractToFile(file, true);
                }
                done += e.Length;
                progress((int)(done * 1000 / total));
            }
        }
    }

    [STAThread]
    static void Main(string[] args)
    {
        Application.EnableVisualStyles();
        Exception error = null;
        using (Form f = new Form())
        {
            float k;
            using (Graphics g = f.CreateGraphics()) k = g.DpiX / 96f;
            f.Text = Title;
            f.Font = new Font("Segoe UI", 10f);
            f.Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath);
            f.FormBorderStyle = FormBorderStyle.FixedDialog;
            f.MinimizeBox = f.MaximizeBox = f.ControlBox = false;
            f.StartPosition = FormStartPosition.CenterScreen;
            f.ClientSize = new Size((int)(380 * k), (int)(84 * k));
            Label label = new Label();
            label.Text = "Preparing…";
            label.SetBounds((int)(20 * k), (int)(14 * k), (int)(340 * k), (int)(24 * k));
            ProgressBar bar = new ProgressBar();
            bar.Maximum = 1000;
            bar.SetBounds((int)(20 * k), (int)(44 * k), (int)(340 * k), (int)(16 * k));
            f.Controls.Add(label);
            f.Controls.Add(bar);
            f.Shown += delegate
            {
                Thread t = new Thread(delegate()
                {
                    try { Unpack(delegate(int p) { f.BeginInvoke((Action)delegate { bar.Value = p; }); }); }
                    catch (Exception e) { error = e; }
                    f.BeginInvoke((Action)f.Close);
                });
                t.IsBackground = true;
                t.Start();
            };
            Application.Run(f);
        }
        try
        {
            if (error != null) throw error;
            ProcessStartInfo p = new ProcessStartInfo(Path.Combine(Target, Exe), string.Join(" ", args));
            p.UseShellExecute = false;
            p.WorkingDirectory = Path.GetDirectoryName(p.FileName);
            Process.Start(p);
        }
        catch (Exception e)
        {
            MessageBox.Show("The app could not be started.\n\n" + e.Message, Title,
                            MessageBoxButtons.OK, MessageBoxIcon.Error);
            Environment.ExitCode = 1;
        }
    }
}
