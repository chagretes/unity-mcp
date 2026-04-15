using MCPForUnity.Editor.Helpers;
using MCPForUnity.Editor.Setup;
using MCPForUnity.Editor.Windows;
using UnityEditor;
using UnityEngine;

namespace MCPForUnity.Editor.MenuItems
{
    public static class MCPForUnityMenu
    {
        [MenuItem("Window/MCP For Unity/Toggle MCP Window %#m", priority = 1)]
        public static void ToggleMCPWindow()
        {
            if (MCPForUnityEditorWindow.HasAnyOpenWindow())
            {
                MCPForUnityEditorWindow.CloseAllOpenWindows();
            }
            else
            {
                MCPForUnityEditorWindow.ShowWindow();
            }
        }

        [MenuItem("Window/MCP For Unity/Quick Setup (HTTP)", priority = 2)]
        public static async void QuickSetup()
        {
            var result = await QuickSetupCommand.RunAsync(quiet: false);
            if (result.Success)
            {
                string msg =
                    $"MCP Quick Setup complete!\n\n" +
                    $"Server URL: {result.HttpUrl}\n" +
                    $"WebSocket:  ws://{GetHostPort(result.HttpUrl)}/hub/plugin\n" +
                    $"MCP endpoint: {result.HttpUrl}/mcp\n\n" +
                    $"Auto-start on editor load: {(result.AutoStartEnabled ? "Enabled" : "Disabled")}\n\n" +
                    "Unity is now connected and ready for AI assistants and CLI sessions.";
                EditorUtility.DisplayDialog("MCP Quick Setup", msg, "OK");
            }
            else if (!string.IsNullOrEmpty(result.Error))
            {
                EditorUtility.DisplayDialog("MCP Quick Setup", result.Error, "OK");
            }
        }

        [MenuItem("Window/MCP For Unity/Local Setup Window", priority = 3)]
        public static void ShowSetupWindow()
        {
            SetupWindowService.ShowSetupWindow();
        }


        [MenuItem("Window/MCP For Unity/Edit EditorPrefs", priority = 4)]
        public static void ShowEditorPrefsWindow()
        {
            EditorPrefsWindow.ShowWindow();
        }

        private static string GetHostPort(string url)
        {
            if (string.IsNullOrEmpty(url)) return "127.0.0.1:8080";
            try
            {
                var uri = new System.Uri(url);
                return $"{uri.Host}:{uri.Port}";
            }
            catch
            {
                return "127.0.0.1:8080";
            }
        }
    }
}
