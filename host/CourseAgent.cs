using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Text;
using System.Threading.Tasks;
using System.Web.Script.Serialization;

namespace StillToday;

internal static class CourseAgent
{
    private static readonly System.Threading.SemaphoreSlim Sources = new(1, 1);
    public static async Task<object> Run(Dictionary<string, object> request)
    {
        var op = request["op"] as string;
        if (op != "sync" && op != "add_source" && op != "remove_source" && op != "import" && op != "remove_doc")
            return await Launch(request);
        await Sources.WaitAsync();
        try { return await Launch(request); } finally { Sources.Release(); }
    }
    private static async Task<object> Launch(Dictionary<string, object> request)
    {
        var exe = Path.Combine(AppDomain.CurrentDomain.BaseDirectory, "CourseAgent.exe");
        if (!File.Exists(exe))
            return new { ok = false, error = "CourseAgent.exe is missing from the application folder." };
        var json = new JavaScriptSerializer { MaxJsonLength = 16000000 };
        var info = new ProcessStartInfo(exe)
        {
            UseShellExecute = false, CreateNoWindow = true,
            RedirectStandardInput = true, RedirectStandardOutput = true, RedirectStandardError = true,
            StandardOutputEncoding = Encoding.UTF8,
        };
        using var process = Process.Start(info);
        var output = process.StandardOutput.ReadToEndAsync();
        var errors = process.StandardError.ReadToEndAsync();
        var input = Encoding.UTF8.GetBytes(json.Serialize(request));
        await process.StandardInput.BaseStream.WriteAsync(input, 0, input.Length);
        process.StandardInput.Close();
        var finished = Task.WhenAll(output, errors);
        if (await Task.WhenAny(finished, Task.Delay(TimeSpan.FromMinutes(9))) != finished)
        {
            if (!process.HasExited) process.Kill();
            return new { ok = false, error = "The course assistant timed out. Retry the request." };
        }
        var body = await output;
        if (body.Length == 0)
            return new { ok = false, error = "The course assistant could not start. Check the portable application files." };
        return json.DeserializeObject(body);
    }
}

