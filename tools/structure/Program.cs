using System.Buffers;
using System.IO.Compression;
using System.Runtime.InteropServices;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using static System.Buffers.Binary.BinaryPrimitives;

// Private worker. The input is the verified RDAR plan from tools/structures.py.
// Each index file is a commit marker for exactly one completed binary shard.
static class Program
{
    [DllImport("kernel32.dll", EntryPoint="LoadLibraryExW", CharSet=CharSet.Unicode, ExactSpelling=true)]
    static extern nint Load(string path, nint file, uint flags);
    delegate int Decompress(nint src, nuint size, nint dst, nuint raw);
    static Decompress kraken = null!;
    static unsafe void Expand(byte[] src, int size, byte[] dest, int raw)
    {
        fixed (byte* s=src,d=dest)
            if (size<=8 || ReadInt32LittleEndian(src.AsSpan(4))!=raw ||
                kraken((nint)(s+8),(nuint)(size-8),(nint)d,(nuint)raw)!=raw)
                throw new InvalidDataException("Invalid compressed block");
    }

    record Batch(string Stem, string Source, string[] Rows);
    static IEnumerable<Batch> Plan(string dir)
    {
        using var file=File.OpenText(Path.Combine(dir,"jobs.tsv"));
        while(file.ReadLine() is string head)
        {
            var h=head.Split('\t');
            var rows=new string[int.Parse(h[2])];
            for(int i=0;i<rows.Length;i++) rows[i]=file.ReadLine()??throw new EndOfStreamException();
            yield return new Batch(Path.Combine(dir,int.Parse(h[0]).ToString()),h[1],rows);
        }
    }
    static void Run(Batch batch)
    {
        var stem=batch.Stem;
        if(File.Exists(stem+".idx")) return;
        using var src=new FileStream(batch.Source,FileMode.Open,FileAccess.Read,FileShare.Read,1,FileOptions.RandomAccess);
        using(var bin=new FileStream(stem+".part",FileMode.Create,FileAccess.Write,FileShare.None,262144))
        using(var idx=File.CreateText(stem+".tmp"))
        foreach(var line in batch.Rows)
        {
            var cols=line.Split('\t');
            long pos=long.Parse(cols[0]);
            int size=int.Parse(cols[1]), raw=int.Parse(cols[2]);
            if(size is <=0 or >67108864 || raw is <160 or >67108864) throw new InvalidDataException();
            byte[] input=ArrayPool<byte>.Shared.Rent(size+64), output=ArrayPool<byte>.Shared.Rent(raw+64);
            try {
                src.Position=pos;
                src.ReadExactly(input,0,size);
                bool packed=input.AsSpan(0,4).SequenceEqual("KARK"u8);
                if(packed) Expand(input,size,output,raw);
                else if(size!=raw) throw new InvalidDataException();
                var data=packed?output:input;
                if(!SHA256.HashData(data.AsSpan(0,raw)).SequenceEqual(Convert.FromHexString(cols[3])))
                    throw new InvalidDataException("First segment differs from the snapshot");
                new Resource(data,raw,bin).Write(idx,cols[3]);
            } finally {
                ArrayPool<byte>.Shared.Return(output);
                ArrayPool<byte>.Shared.Return(input);
            }
        }
        File.Move(stem+".part",stem+".bin",true);
        File.Move(stem+".tmp",stem+".idx",true);
    }
    static void Main(string[] args)
    {
        string dir=args[0];
        var dll=args.Length>2 ? Path.GetFullPath(args[2]) : Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData),
            @"EDGEkit\User\globalStorage\edgemodders.redcode-cyberpunk\bridge\0.24.0\kraken.dll");
        using var pin=File.OpenRead(dll);
        if(pin.Length!=214016 || Convert.ToHexStringLower(SHA256.HashData(pin))!="41827e9ce3b4e8a9f8743a6a71d7a893a8ed80b6266e1ecf02b62949ddc4e939")
            throw new InvalidDataException("Unknown decoder");
        kraken=Marshal.GetDelegateForFunctionPointer<Decompress>(NativeLibrary.GetExport(Load(dll,0,0x800),"Kraken_Decompress"));
        foreach(var line in File.ReadLines(Path.Combine(dir,"enums.txt"))) Resource.Enums.Add(line);
        foreach(var line in File.ReadLines(Path.Combine(dir,"flags.txt"))) Resource.Flags.Add(line);
        int count=0;
        Parallel.ForEach(Plan(dir),new ParallelOptions{MaxDegreeOfParallelism=Math.Clamp(int.Parse(args[1]),1,8)}, b=>{
            Run(b);
            if(Interlocked.Increment(ref count)%10==0) Console.WriteLine($"{DateTime.Now:T} {count} shards");
        });
    }
}

sealed class Resource(byte[] data,int length,Stream output)
{
    public static readonly HashSet<string> Enums=new(), Flags=new();
    readonly record struct Field(string Path,string Type,int Offset,int Size,string Kind,string? Value,int Index=-1);
    readonly List<Field> fields=new();
    readonly List<(int Chunk,Field Field)> refs=new(), handles=new();
    string?[] names=[];
    int strings, stringsEnd, nameTable, chunks, buffers, imports, total, opaque, unknown, arrays;
    int I(int p)=>ReadInt32LittleEndian(data.AsSpan(p));
    int U(int p)=>ReadUInt16LittleEndian(data.AsSpan(p));
    int At(int t)=>I(40+12*t);
    int Count(int t)=>I(44+12*t);
    string Digest(int p,int size)=>Convert.ToHexStringLower(SHA256.HashData(data.AsSpan(p,size)));
    string Name(int index)
    {
        if(index>=names.Length) throw new InvalidDataException("Name index");
        if(names[index] is string name) return name;
        int p=strings+I(nameTable+8*index);
        if(p<strings || p>=stringsEnd) throw new InvalidDataException("String offset");
        int end=Array.IndexOf(data,(byte)0,p,stringsEnd-p);
        if(end<0) throw new InvalidDataException("Unterminated name");
        return names[index]=Encoding.UTF8.GetString(data,p,end-p);
    }
    static int Width(string t)=>t switch {
        "Bool" or "Uint8" or "Int8"=>1,
        "Uint16" or "Int16" or "CName" or "serializationDeferredDataBuffer"=>2,
        "Uint32" or "Int32" or "Float" or "DataBuffer"=>4,
        "Uint64" or "Int64" or "Double" or "CRUID" or "TweakDBID" or "NodeRefID"=>8,
        _=>0
    };

    // Read one delimited field or one element in an array. Commit nested values
    // only if their framing validates. Never search arbitrary bytes for links.
    int Value(string path,string type,int p,int end,int depth,bool bounded)
    {
        if(depth>32 || fields.Count>=1500000 || p>=end) return -1;
        int size=end-p;
        if(type.StartsWith("array:",StringComparison.Ordinal) || type.StartsWith('[') || type.StartsWith("static:",StringComparison.Ordinal))
        {
            int sep=type.StartsWith('[')?type.IndexOf(']'):type.StartsWith("static:",StringComparison.Ordinal)?type.IndexOf(','):5;
            if(size<4 || sep<1) return -1;
            string element=type[(sep+1)..];
            int n=I(p), w=Width(element);
            if(n<0 || n>size-4) return -1;
            if(n>256 && w>0 && (long)n*w<=size-4 && element is not ("CName" or "DataBuffer" or "serializationDeferredDataBuffer"))
            {
                fields.Add(new(path,type,p,4+n*w,"bulk",$"{n} × {w} bytes · sha256 {Digest(p+4,n*w)}"));
                return p+4+n*w;
            }
            if(n>100000) return -1;
            int start=fields.Count, cursor=p+4;
            fields.Add(default);
            for(int i=0;i<n;i++){
                cursor=Value($"{path}[{i}]",element,cursor,end,depth+1,false);
                if(cursor<0) return -1;
            }
            fields[start]=new(path,type,p,cursor-p,"array",n.ToString());
            return cursor;
        }
        if(Flags.Contains(type)){
            int cursor=p;
            var bits=new List<string>();
            while(cursor+2<=end){
                int id=U(cursor);cursor+=2;
                if(id==0){
                    fields.Add(new(path,type,p,cursor-p,"flags",string.Join(" | ",bits)));
                    return cursor;
                }
                if(id>=names.Length || bits.Count>=64) return -1;
                bits.Add(Name(id));
            }
            return -1;
        }
        if(type=="Variant"){
            if(size<6 || U(p)>=names.Length || I(p+2)<4 || I(p+2)>size-2) return -1;
            var inner=Name(U(p));
            int n=I(p+2)+2;
            fields.Add(new(path,type,p,n,"variant",inner));
            if(n>6) Delimited(path+".value",inner,p+6,n-6,depth+1);
            return p+n;
        }
        if(type=="SharedDataBuffer"){
            if(size<4 || I(p)<0 || I(p)>size-4) return -1;
            fields.Add(new(path,type,p,I(p)+4,"inline","sha256 "+Digest(p+4,I(p))));
            return p+4+I(p);
        }
        if(type=="Guid" && size>=16){
            fields.Add(new(path,type,p,16,"scalar",new Guid(data.AsSpan(p,16)).ToString()));
            return p+16;
        }
        int width=Width(type);
        string kind="scalar";
        int limit=-1;
        if(type.StartsWith("rRef:",StringComparison.Ordinal)||type.StartsWith("raRef:",StringComparison.Ordinal)){
            width=2; kind="import"; limit=imports;
        } else if(type.StartsWith("handle:",StringComparison.Ordinal)||type.StartsWith("whandle:",StringComparison.Ordinal)){
            width=4; kind="handle"; limit=chunks;
        } else if(type is "DataBuffer" or "serializationDeferredDataBuffer"){
            kind="buffer"; limit=buffers;
        } else if(Enums.Contains(type)){width=2;kind="enum";}
        if(width>size) return -1;
        if(limit>=0){
            int raw=width==2?U(p):I(p);
            if(type=="DataBuffer"){
                if(raw>=0 && raw!=0){
                    if(raw>size-4) return -1;
                    fields.Add(new(path,type,p,raw+4,"inline","sha256 "+Digest(p+4,raw)));
                    return p+4+raw;
                }
                raw&=int.MaxValue;
            }
            if(raw<0 || raw>limit) return -1;
            fields.Add(new(path,type,p,width,raw==0?"null":kind,raw==0?null:(raw-1).ToString(),raw-1));
            return p+width;
        }
        if(width>0){
            if((kind=="enum" || type=="CName") && U(p)>=names.Length) return -1;
            string value=type switch {
                "Bool"=>data[p]==0?"false":data[p]==1?"true":data[p].ToString(),
                "Uint8"=>data[p].ToString(),"Int8"=>((sbyte)data[p]).ToString(),
                "Int16"=>((short)U(p)).ToString(),"Uint16"=>U(p).ToString(),
                "Uint32"=>((uint)I(p)).ToString(),"Int32"=>I(p).ToString(),
                "Float"=>BitConverter.ToSingle(data,p).ToString("R"),
                "Double"=>BitConverter.ToDouble(data,p).ToString("R"),
                "Int64"=>BitConverter.ToInt64(data,p).ToString(),
                "Uint64" or "CRUID" or "TweakDBID" or "NodeRefID"=>BitConverter.ToUInt64(data,p).ToString(),
                _=>Name(U(p))
            };
            fields.Add(new(path,type,p,width,kind,value));
            return p+width;
        }
        if(type=="String" || type=="NodeRef"){
            int cursor=p;
            int b=data[cursor++], n=b&63, shift=6;
            bool utf8=(b&128)!=0, more=(b&64)!=0;
            while(more){
                if(cursor>=end || shift>27) return -1;
                int next=data[cursor++]; n|=(next&127)<<shift; shift+=7; more=(next&128)!=0;
            }
            if(n<0 || n>(end-cursor)/(utf8?1:2)) return -1;
            int bytes=n*(utf8?1:2);
            string s=n>256?$"{n} units · sha256 {Digest(cursor,bytes)}":(utf8?Encoding.UTF8:Encoding.Unicode).GetString(data,cursor,bytes);
            fields.Add(new(path,type,p,cursor+bytes-p,"text",s));
            return cursor+bytes;
        }
        if(size<3 || data[p]!=0) return -1;
        int parent=fields.Count;
        fields.Add(default);
        int stop=Object(path+".",p,end,depth);
        if(stop<0) return -1;
        fields[parent]=new(path,type,p,stop-p,"object",null);
        return stop;
    }
    void Delimited(string path,string type,int p,int size,int depth)
    {
        int start=fields.Count;
        if(Value(path,type,p,p+size,depth,true)!=p+size){
            fields.RemoveRange(start,fields.Count-start);
            fields.Add(new(path,type,p,size,"opaque","sha256 "+Digest(p,size)));
        }
    }
    int Object(string prefix,int p,int end,int depth)
    {
        if(p>=end || data[p++]!=0) return -1;
        while(p+2<=end){
            int id=U(p);
            if(id==0) return p+2;
            if(end-p<8 || id>=names.Length || U(p+2)>=names.Length) return -1;
            int size=I(p+4)-4;
            if(size<0 || size>end-p-8) return -1;
            string path=prefix+Name(id), type=Name(U(p+2));
            p+=8;
            Delimited(path,type,p,size,depth+1);
            p+=size;
        }
        return -1;
    }
    int Counted(string path,string type,int p,int end)
    {
        if(p<0 || p>=end || data[p]>=128) return -1;
        int a=p, b=data[p++], n=b&63, shift=6;
        bool more=(b&64)!=0;
        while(more){
            if(p>=end || shift>27) return -1;
            b=data[p++];n|=(b&127)<<shift;shift+=7;more=(b&128)!=0;
        }
        if(n<0 || n>100000 || n>end-p) return -1;
        int slot=fields.Count;
        fields.Add(default);
        for(int i=0;i<n;i++){
            p=Value($"{path}[{i}]",type,p,end,0,false);
            if(p<0) return -1;
        }
        fields[slot]=new(path,"array:"+type,a,p-a,"array",n.ToString());
        return p;
    }
    bool Appendix(string cls,int p,int end)
    {
        if(cls=="CMaterialInstance" && end-p>=4){
            int n=I(p);
            if(n<0 || n>(end-p-4)/8 || n>100000) return false;
            fields.Add(new("values","array:CKeyValuePair",p,end-p,"array",n.ToString()));
            p+=4;
            for(int i=0;i<n;i++){
                if(end-p<8 || I(p)<8 || I(p)>end-p || U(p+4)>=names.Length || U(p+6)>=names.Length) return false;
                Delimited($"values[{i}]."+Name(U(p+4)),Name(U(p+6)),p+8,I(p)-8,0);
                p+=I(p);
            }
        } else if(cls=="CMaterialTemplate"){
            for(int i=0;p<end && fields.Count<500000;i++){
                int n=data[p++];
                if(n*5>end-p) return false;
                fields.Add(new($"parameterInfo[{i}]","array:CMaterialParameterInfo",p-1,1+5*n,"array",n.ToString()));
                for(int j=0;j<n;j++,p+=5){
                    var path=$"parameterInfo[{i}][{j}].";
                    if(Value(path+"type","Uint8",p,end,0,false)<0 ||
                       Value(path+"offset","Uint16",p+1,end,0,false)<0 ||
                       Value(path+"name","CName",p+3,end,0,false)<0) return false;
                }
            }
        } else if(cls=="worldStreamingSector" && end-p>=12 && I(p+4)==end-p-4){
            Value("version","Int32",p,end,0,false);
            p=Value("nodeData","DataBuffer",p+8,end,0,false);
            p=Counted("nodes","handle:worldNode",p,end);
            p=Counted("nodeRefs","NodeRef",p,end);
            p=Counted("variantIndices","Int32",p,end);
            if(p<0 || end-p!=4) return false;
            p=Value("persistentNodeIndex","Int32",p,end,0,false);
        } else if(cls=="physicsColliderMesh" && end-p>=3){
            Value("unk1","Uint16",p,end,0,false);
            p=Counted("unk2","Uint16",p+2,end);
        } else if(cls=="animRig"){
            var bones=fields.Find(f=>f.Path=="boneNames");
            if(!int.TryParse(bones.Value,out var n) || n>100000 || end-p!=n*50) return false;
            for(int i=0;i<n;i++,p+=2) Value($"boneParentIndexes[{i}]","Int16",p,end,0,false);
            for(int i=0;i<n;i++,p+=48){
                string path=$"boneTransforms[{i}].";
                for(int j=0;j<3;j++){
                    var v=string.Join(", ",Enumerable.Range(0,4).Select(k=>BitConverter.ToSingle(data,p+16*j+4*k).ToString("R")));
                    string name=j==0?"translation":j==1?"rotation":"scale";
                    fields.Add(new(path+name,j==1?"Quaternion":"Vector4",p+j*16,16,"vector",v));
                }
            }
        }
        return p==end;
    }
    static void FieldJson(Utf8JsonWriter w,Field f)
    {
        w.WriteStartArray(); w.WriteStringValue(f.Path); w.WriteStringValue(f.Type);
        w.WriteNumberValue(f.Offset); w.WriteNumberValue(f.Size); w.WriteStringValue(f.Kind);
        w.WriteStringValue(f.Value); w.WriteNumberValue(f.Index); w.WriteEndArray();
    }
    long Zip(Action<Utf8JsonWriter> write)
    {
        long start=output.Position;
        using(var z=new ZLibStream(output,CompressionLevel.Fastest,true))
        using(var w=new Utf8JsonWriter(z)){
            w.WriteStartArray(); write(w); w.WriteEndArray();
        }
        return start;
    }
    public void Write(StreamWriter index,string digest)
    {
        strings=At(0); stringsEnd=strings+Count(0); nameTable=At(1);
        names=new string?[Count(1)];
        chunks=Count(4); buffers=Count(5); imports=Count(2);
        if(chunks<1 || I(24)>length) throw new InvalidDataException("Invalid export table");
        string root=Name(U(At(4)));
        var directory=new List<object[]>();
        var page=new MemoryStream();
        using var writer=new Utf8JsonWriter(page);
        writer.WriteStartArray();
        int group=0;
        void Flush(){
            writer.WriteEndArray(); writer.Flush();
            long start=output.Position;
            using(var z=new ZLibStream(output,CompressionLevel.Fastest,true)) page.WriteTo(z);
            for(int k=group;k<directory.Count;k++){
                directory[k][8]=start;
                directory[k][9]=output.Position-start;
            }
            group=directory.Count;
            page.SetLength(0); writer.Reset(page); writer.WriteStartArray();
        }
        for(int i=0;i<chunks;i++){
            int at=At(4)+i*24, pos=I(at+12), size=I(at+8);
            if(pos<0 || size<0 || pos>I(24)-size) throw new InvalidDataException("Invalid chunk span");
            fields.Clear();
            int stop=Object("",pos,pos+size,0);
            if(stop<0){ fields.Clear(); stop=pos; }
            else if(stop<pos+size){
                int start=fields.Count;
                if(Appendix(Name(U(at)),stop,pos+size)) stop=pos+size;
                else fields.RemoveRange(start,fields.Count-start);
            }
            string? label=null;
            int gaps=pos+size-stop, opaqueCount=0;
            // Large objects have an independent table of field pages. A byte jump
            // touches one page even in a sector list with half a million fields.
            List<long[]>? pages=null;
            if(fields.Count>4000){
                pages=new();
                for(int first=0;first<fields.Count;first+=4000){
                    int last=Math.Min(first+4000,fields.Count);
                    long start=Zip(w=>{
                        for(int j=first;j<last;j++) FieldJson(w,fields[j]);
                    });
                    pages.Add([first,fields[first].Offset,start,output.Position-start]);
                }
            }
            writer.WriteStartArray();
            foreach(var f in fields){
                if(f.Kind=="opaque"){gaps+=f.Size;opaqueCount++;}
                if(f.Kind=="array" || f.Kind=="bulk") arrays++;
                if(f.Kind=="import") refs.Add((i,f));
                if(f.Kind=="handle") handles.Add((i,f));
                if(f.Path is "name" or "componentName" or "appearanceName") label??=f.Value;
                if(pages==null) FieldJson(writer,f);
                if(writer.BytesPending>131072) writer.Flush();
            }
            writer.WriteEndArray();
            total+=fields.Count; opaque+=opaqueCount; unknown+=gaps;
            directory.Add([Name(U(at)),label!,U(at+2),(uint)I(at+4),pos,size,gaps,fields.Count,0,0,i-group,
                           stop<pos+size?Digest(stop,pos+size-stop):null!,stop,(uint)I(at+16),(uint)I(at+20),opaqueCount,pages!]);
            if(page.Length+writer.BytesPending>524288 || i==chunks-1) Flush();
        }
        long links=Zip(w=>{
            foreach(var (chunk,f) in refs){
                w.WriteStartArray(); w.WriteNumberValue(f.Index); w.WriteNumberValue(chunk); w.WriteStringValue(f.Path);
                w.WriteNumberValue(f.Offset); w.WriteStringValue(f.Type); w.WriteEndArray();
            }
        });
        long meta=Zip(w=>{
            JsonSerializer.Serialize(w,directory);
            w.WriteStartArray();
            for(int i=0;i<buffers;i++){
                int p=At(5)+24*i;
                w.WriteStartArray();
                for(int j=0;j<6;j++) w.WriteNumberValue((uint)I(p+4*j));
                w.WriteEndArray();
            }
            w.WriteEndArray();
            w.WriteStartArray();
            for(int i=0;i<Count(6);i++){
                int p=At(6)+16*i;
                w.WriteStartArray(); w.WriteNumberValue(I(p)-1); w.WriteNumberValue(I(p+4));
                w.WriteStringValue(BitConverter.ToUInt64(data,p+8).ToString()); w.WriteEndArray();
            }
            w.WriteEndArray();
            w.WriteStartArray();
            foreach(var (chunk,f) in handles){
                w.WriteStartArray();w.WriteNumberValue(f.Index);w.WriteNumberValue(chunk);
                w.WriteStringValue(f.Path);w.WriteNumberValue(f.Offset);w.WriteEndArray();
            }
            w.WriteEndArray();
        });
        index.WriteLine(string.Join('\t',digest,root,chunks,total,buffers,refs.Count,handles.Count,arrays,opaque,unknown,
            links,meta,output.Position-meta,refs.Select(r=>r.Field.Index).Distinct().Count()));
    }
}
