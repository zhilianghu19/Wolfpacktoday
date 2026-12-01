using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.IO.Pipes;
using System.Security.AccessControl;
using System.Security.Cryptography;
using System.Security.Principal;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading.Tasks;
using System.Windows.Forms;
using Microsoft.Win32;

namespace StillToday;

internal static class MoodleSignIn
{
    private const string Prefix = "wolfpacktoday-auth-";

    // Only a live, user-initiated login registers this randomly named callback.
    public static void Forward(string callback)
    {
        if (callback == null || callback.Length > 4096) return;
        var match = Regex.Match(callback, @"^(wolfpacktoday-auth-[a-f0-9]{32})://token=([^?#]+)$");
        if (!match.Success) return;
        try
        {
            using var pipe = new NamedPipeClientStream(".", match.Groups[1].Value, PipeDirection.Out);
            pipe.Connect(1500);
            using var output = new StreamWriter(pipe);
            output.WriteLine(match.Groups[2].Value);
        }
        catch (IOException) { }
        catch (TimeoutException) { }
    }

    public static async Task<object> Connect(string site)
    {
        if (!Uri.TryCreate(site?.Trim(), UriKind.Absolute, out var root) || root.Scheme != "https" ||
            !root.Host.EndsWith(".ncsu.edu", StringComparison.OrdinalIgnoreCase) || !root.IsDefaultPort ||
            root.UserInfo.Length > 0 || root.PathAndQuery != "/" || root.Fragment.Length > 0)
            return new { ok = false, error = "Enter the HTTPS root of your NC State Moodle site." };

        var address = root.GetLeftPart(UriPartial.Authority);
        var nonce = Guid.NewGuid().ToString("N");
        var scheme = Prefix + Guid.NewGuid().ToString("N");
        var path = @"Software\Classes\" + scheme;
        var access = new PipeSecurity();
        access.SetAccessRuleProtection(true, false);
        access.AddAccessRule(new PipeAccessRule(WindowsIdentity.GetCurrent().User, PipeAccessRights.FullControl, AccessControlType.Allow));
        using var pipe = new NamedPipeServerStream(scheme, PipeDirection.In, 1, PipeTransmissionMode.Byte,
            PipeOptions.Asynchronous, 4096, 4096, access);
        try
        {
            using (var key = Registry.CurrentUser.CreateSubKey(path))
            {
                key.SetValue("", "URL:Wolfpack Today Moodle sign-in");
                key.SetValue("URL Protocol", "");
                using var command = key.CreateSubKey(@"shell\open\command");
                command.SetValue("", "\"" + Application.ExecutablePath + "\" --moodle-callback \"%1\"");
            }
            var receive = Receive(pipe);
            Process.Start(new ProcessStartInfo(address + "/admin/tool/mobile/launch.php?service=moodle_mobile_app&passport=" +
                nonce + "&urlscheme=" + scheme) { UseShellExecute = true });
            if (await Task.WhenAny(receive, Task.Delay(TimeSpan.FromMinutes(4))) != receive)
                return new { ok = false, error = "Sign-in timed out. Your site must allow mobile SSO and this app's callback. Calendar or RSS subscriptions are also available." };
            var payload = await receive;
            var token = ReadToken(payload, address, nonce);
            if (token == null)
                return new { ok = false, error = "Moodle returned an unreadable or mismatched sign-in reply. Start a new sign-in from the widget and finish it in the same browser tab." };
            return await CourseAgent.Run(new Dictionary<string, object> { ["op"] = "add_source",
                ["p"] = new Dictionary<string, object> { ["kind"]="moodle", ["url"]=address, ["token"]=token } });
        }
        finally { Registry.CurrentUser.DeleteSubKeyTree(path, false); }
    }

    internal static string ReadToken(string payload, string address, string nonce)
    {
        if (string.IsNullOrEmpty(payload) || payload.Length > 4096) return null;
        var encoded = Uri.UnescapeDataString(payload).Trim().Replace('-', '+').Replace('_', '/');
        using var md5 = MD5.Create();
        var expected = BitConverter.ToString(md5.ComputeHash(Encoding.UTF8.GetBytes(address + nonce))).Replace("-", "").ToLowerInvariant();
        // A browser may append a root path to a scheme://authority callback.
        foreach (var candidate in new[] { encoded, encoded.TrimEnd('/') })
        {
            try
            {
                var padded = candidate.PadRight((candidate.Length + 3) / 4 * 4, '=');
                var fields = Encoding.UTF8.GetString(Convert.FromBase64String(padded)).Split(new[] { ":::" }, StringSplitOptions.None);
                if (fields.Length >= 2 && fields[0] == expected && Regex.IsMatch(fields[1], "^[a-zA-Z0-9]{16,128}$"))
                    return fields[1];
            }
            catch (FormatException) { /* Try the browser-normalized form. */ }
        }
        return null;
    }

    private static async Task<string> Receive(NamedPipeServerStream pipe)
    {
        await pipe.WaitForConnectionAsync();
        using var reader = new StreamReader(pipe);
        return await reader.ReadLineAsync();
    }
}

