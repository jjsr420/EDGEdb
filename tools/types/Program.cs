// Read declaration metadata only. Never run WolvenKit constructors or getters.
using System.Globalization;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Security.Cryptography;
using System.Text.Json;

using var context = new MetadataLoadContext(new PathAssemblyResolver(
    Directory.GetFiles(RuntimeEnvironment.GetRuntimeDirectory(), "*.dll")));
Assembly Pinned(string file, string sha256)
{
    var bytes = File.ReadAllBytes(Path.Combine(args[0], file));
    if (!Convert.ToHexString(SHA256.HashData(bytes)).Equals(sha256, StringComparison.OrdinalIgnoreCase))
        throw new InvalidDataException($"Unrecognized {file} in REDbridge 0.24.0.");
    return context.LoadFromByteArray(bytes);
}

Pinned("WolvenKit.Core.dll", args[1]);
var red = Pinned("WolvenKit.RED4.dll", args[2]);
var redType = red.GetType("WolvenKit.RED4.Types.IRedType", true)!;
var enums = red.GetType("WolvenKit.RED4.Types.Enums", true)!;
const BindingFlags Declared = BindingFlags.Public | BindingFlags.Instance | BindingFlags.DeclaredOnly;

static CustomAttributeData? AttributeOf(MemberInfo member, string name) =>
    member.CustomAttributes.FirstOrDefault(a => a.AttributeType.FullName == "WolvenKit.RED4.Types." + name);

static string? RedName(MemberInfo member) =>
    AttributeOf(member, "REDAttribute")?.ConstructorArguments.FirstOrDefault().Value as string;

static object? Option(CustomAttributeData? data, string name) =>
    data?.NamedArguments.FirstOrDefault(a => a.MemberName == name).TypedValue.Value;

static string TypeName(Type type) => RedName(type) ?? type.Name;

// RED type expressions carry the bounds of nested static and fixed arrays on
// the property attribute. CEnum and CBitField use the enum's own RED name.
static string Expression(Type type, Queue<int> bounds)
{
    if (!type.IsGenericType)
        return TypeName(type);
    var outer = type.GetGenericTypeDefinition();
    var prefix = outer.Name switch
    {
        "CEnum`1" or "CBitField`1" => "",
        "CArrayFixedSize`1" => $"[{bounds.Dequeue()}]",
        "CStatic`1" => $"static:{bounds.Dequeue()},",
        _ => TypeName(outer) + ":"
    };
    return prefix + Expression(type.GetGenericArguments().Single(), bounds);
}

static object Property(PropertyInfo property)
{
    var attr = AttributeOf(property, "REDAttribute")!;
    var flags = (IEnumerable<CustomAttributeTypedArgument>)attr.ConstructorArguments.Last().Value!;
    var bounds = new Queue<int>(flags.Select(a => (int)a.Value!));
    var settings = AttributeOf(property, "REDPropertyAttribute");
    var order = AttributeOf(property, "OrdinalOverrideAttribute");
    return new {
        name = RedName(property),
        type = Expression(property.PropertyType, bounds),
        ordinal = AttributeOf(property, "OrdinalAttribute")?.ConstructorArguments[0].Value,
        before = Option(order, "Before"),
        after = Option(order, "After"),
        ignored = Option(settings, "IsIgnored") as bool? ?? false,
    };
}

using var output = new StreamWriter(Console.OpenStandardOutput(), new System.Text.UTF8Encoding(false));
void Emit(object item) => output.WriteLine(JsonSerializer.Serialize(item));
Emit(new {
    assembly = red.GetName().Name,
    version = red.GetName().Version!.ToString(),
    moduleId = red.ManifestModule.ModuleVersionId,
});
var types = red.GetTypes().Where(t => t.DeclaringType == enums && t.IsEnum ||
    t.IsPublic && t.Namespace == "WolvenKit.RED4.Types" && !t.IsInterface && redType.IsAssignableFrom(t))
    .ToHashSet();
foreach (var type in types.OrderBy(TypeName, StringComparer.Ordinal))
{
    var parent = type.BaseType;
    if (parent is { IsGenericType: true })
        parent = parent.GetGenericTypeDefinition();
    Emit(new {
        name = TypeName(type),
        managedName = type.Name,
        parent = parent != null && types.Contains(parent) ? TypeName(parent) : null,
        kind = type.IsEnum ? "enum" : type.IsGenericTypeDefinition ? "wrapper" :
               type.IsValueType ? "struct" : "class",
        flags = type.IsEnum && type.CustomAttributes.Any(a => a.AttributeType.FullName == "System.FlagsAttribute"),
        underlyingType = type.IsEnum ? type.GetEnumUnderlyingType().Name : null,
        properties = type.GetProperties(Declared).Where(p => RedName(p) != null).Select(Property),
        values = type.IsEnum ? type.GetFields(BindingFlags.Public | BindingFlags.Static).Select(f => new {
            name = RedName(f) ?? f.Name,
            value = Convert.ToString(f.GetRawConstantValue(), CultureInfo.InvariantCulture)
        }) : []
    });
}
