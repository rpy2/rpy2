typedef unsigned int SEXPTYPE;

const unsigned int NILSXP     =  0;
const unsigned int SYMSXP     =  1;
const unsigned int LISTSXP    =  2;
const unsigned int CLOSXP     =  3;
const unsigned int ENVSXP     =  4;
const unsigned int PROMSXP    =  5;
const unsigned int LANGSXP    =  6;
const unsigned int SPECIALSXP =  7;
const unsigned int BUILTINSXP =  8;
const unsigned int CHARSXP    =  9;
const unsigned int LGLSXP     = 10;
const unsigned int INTSXP     = 13;
const unsigned int REALSXP    = 14;
const unsigned int CPLXSXP    = 15;
const unsigned int STRSXP     = 16;
const unsigned int DOTSXP     = 17;
const unsigned int ANYSXP     = 18;
const unsigned int VECSXP     = 19;
const unsigned int EXPRSXP    = 20;
const unsigned int BCODESXP   = 21;
const unsigned int EXTPTRSXP  = 22;
const unsigned int WEAKREFSXP = 23;
const unsigned int RAWSXP     = 24;
const unsigned int S4SXP      = 25;

const unsigned int NEWSXP     = 30;
const unsigned int FREESXP    = 31;

const unsigned int FUNSXP     = 99;

/* include/R_exts/Complex.h */
#ifdef RPY2_COMPLEX_LEGACY
typedef struct {
    double r;
    double i;
} Rcomplex;
#else
typedef union {
    struct {
    double r;
    double i;
    };
    double _Complex private_data_c;
} Rcomplex;
#endif

/* include/Rinternals.h */
typedef int R_len_t;

#ifdef RPY2_RLEN_LONG
typedef ptrdiff_t R_xlen_t;
#else  /* RPY2_RLEN_LONG */
typedef int R_xlen_t;
#endif  /* RPY2_RLEN_LONG */

/* R_ext/Arith.h */
extern double R_NaN;  /* IEEE NaN */
extern double R_PosInf;  /* IEEE Inf */
extern double R_NegInf;  /* IEEE -Inf */
extern double R_NaReal;	 /* NA_REAL: IEEE */
extern int    R_NaInt;  /* NA_INTEGER:= INT_MIN currently */

typedef unsigned char Rbyte;

struct symsxp_struct {
    struct SEXPREC *pname;
    struct SEXPREC *value;
    struct SEXPREC *internal;
};

struct listsxp_struct {
    struct SEXPREC *carval;
    struct SEXPREC *cdrval;
    struct SEXPREC *tagval;
};

struct envsxp_struct {
    struct SEXPREC *frame;
    struct SEXPREC *enclos;
    struct SEXPREC *hashtab;
};

struct closxp_struct {
    struct SEXPREC *formals;
    struct SEXPREC *body;
    struct SEXPREC *env;
};

struct promsxp_struct {
    struct SEXPREC *value;
    struct SEXPREC *expr;
    struct SEXPREC *env;
};

typedef struct SEXPREC *SEXP;

struct sxpinfo_struct {
    SEXPTYPE type      : 5;
    unsigned int scalar: 1;
    unsigned int alt   : 1;
    unsigned int obj   : 1;
    unsigned int gp    : 16;
    unsigned int mark  : 1;
    unsigned int debug : 1;
    unsigned int trace : 1;
    unsigned int spare : 1;
    unsigned int gcgen : 1;
    unsigned int gccls : 3;
    unsigned int named : 16;
    unsigned int extra : 32;
};

struct primsxp_struct {
int offset;
};

struct vecsxp_struct {
    R_xlen_t length;
    R_xlen_t truelength;
};

typedef struct SEXPREC {
  /* defined as a macro SEXPREC_HEADER in R headers */
  struct sxpinfo_struct sxpinfo;
  struct SEXPREC *attrib;
  struct SEXPREC *gengc_next_node, *gengc_prev_node;
  /* --- */
  union {
    struct primsxp_struct primsxp;
    struct symsxp_struct symsxp;
    struct listsxp_struct listsxp;
    struct envsxp_struct envsxp;
    struct closxp_struct closxp;
    struct promsxp_struct promsxp;
  } u;
} SEXPREC;

typedef struct {
  /* defined as a macro SEXPREC_HEADER in R headers */
  struct sxpinfo_struct sxpinfo;
  struct SEXPREC *attrib;
  struct SEXPREC *gengc_next_node, *gengc_prev_node;
  /* --- */
  struct vecsxp_struct vecsxp;
} VECTOR_SEXPREC, *VECSEXP;

typedef union {
    VECTOR_SEXPREC s;
    double align;
} SEXPREC_ALIGN;

const char* R_CHAR(SEXP x);

/* TODO: Assume no USE_RINTERNALS. */
int (MAYBE_SHARED)(SEXP x);
int (NO_REFERENCES)(SEXP x);

/* include/R_ext/Boolean.h */
typedef enum { FALSE = 0, TRUE } Rboolean;

/* include/Rembedded.h */
int Rf_initialize_R(int ac, char **av);
extern int Rf_initEmbeddedR(int argc, char *argv[]);
extern void R_RunExitFinalizers(void);
extern void Rf_KillAllDevices(void);
extern void R_CleanTempDir(void);

extern void Rf_endEmbeddedR(int fatal);

/* include/R_ext/Memory.h */
void	R_gc(void);

/* include/Rinternals.h */
void R_dot_Last(void);

/* src/include/Rinlinedfunc.h */
void* DATAPTR(SEXP x);

/* include/Rinternals.h */
SEXP (TAG)(SEXP e);
SEXP SET_TAG(SEXP x, SEXP y);

SEXP (CDR)(SEXP e);
SEXP SETCDR(SEXP x, SEXP y);
SEXP Rf_nthcdr(SEXP, int);

SEXP (CAR)(SEXP e);
SEXP SETCAR(SEXP x, SEXP y);

SEXP Rf_getAttrib(SEXP sexp, SEXP what);
SEXP Rf_setAttrib(SEXP x, SEXP what, SEXP n);

SEXP Rf_namesgets(SEXP, SEXP);

int R_has_slot(SEXP sexp, SEXP name);
SEXP R_do_slot(SEXP sexp, SEXP name);
SEXP R_do_slot_assign(SEXP sexp, SEXP name, SEXP value);

SEXP (ATTRIB)(SEXP x);

SEXP Rf_asChar(SEXP sexp);

SEXP Rf_allocLang(int n);
SEXP Rf_allocList(int n);
SEXP Rf_allocVector(SEXPTYPE sexp_t, R_xlen_t n);
SEXP Rf_elt(SEXP, int);

/* Finalization interface */
typedef void (*R_CFinalizer_t)(SEXP);
void R_RegisterCFinalizer(SEXP s, R_CFinalizer_t fun);
void R_RegisterFinalizerEx(SEXP s, SEXP fun, Rboolean onexit);
void R_RegisterCFinalizerEx(SEXP s, R_CFinalizer_t fun, Rboolean onexit);
void R_RunPendingFinalizers(void);

typedef void* (*DL_FUNC)();

SEXP Rf_lang1(SEXP);
SEXP Rf_lang2(SEXP, SEXP);
SEXP Rf_lang3(SEXP, SEXP, SEXP);
SEXP Rf_lang4(SEXP, SEXP, SEXP, SEXP);
SEXP Rf_lang5(SEXP, SEXP, SEXP, SEXP, SEXP);
SEXP Rf_lang6(SEXP, SEXP, SEXP, SEXP, SEXP, SEXP);
R_len_t Rf_length(SEXP x);

SEXP Rf_ScalarComplex(Rcomplex c);
SEXP Rf_ScalarInteger(int n);
SEXP Rf_ScalarLogical(int n);
SEXP Rf_ScalarRaw(Rbyte b);
SEXP Rf_ScalarReal(double f);
SEXP Rf_ScalarString(SEXP s);

/* Integer.*/
int (INTEGER_ELT)(SEXP x, R_xlen_t i);
void SET_INTEGER_ELT(SEXP x, R_xlen_t i, int v);
int *(INTEGER)(SEXP x);

/* Double / real. */
double (REAL_ELT)(SEXP x, R_xlen_t i);
void SET_REAL_ELT(SEXP x, R_xlen_t i, double v);
double *(REAL)(SEXP x);

/* Boolean / logical. */
int (LOGICAL_ELT)(SEXP x, R_xlen_t i);
void SET_LOGICAL_ELT(SEXP x, R_xlen_t i, int v);
int *(LOGICAL)(SEXP x);

/* Complex. */
Rcomplex (COMPLEX_ELT)(SEXP x, R_xlen_t i);
Rcomplex *(COMPLEX)(SEXP x);

/* Bytes / raw. */
Rbyte *(RAW)(SEXP x);
Rbyte (RAW_ELT)(SEXP x, R_xlen_t i);

SEXP (STRING_ELT)(SEXP x, R_xlen_t i);
void SET_STRING_ELT(SEXP x, R_xlen_t i, SEXP v);
const SEXP* STRING_PTR_RO(SEXP source);

SEXP (VECTOR_ELT)(SEXP x, R_xlen_t i);
SEXP SET_VECTOR_ELT(SEXP x, R_xlen_t i, SEXP v);

SEXP Rf_eval(SEXP, SEXP);
SEXP R_tryEval(SEXP, SEXP, int*);

Rboolean R_ToplevelExec(void (*fun)(void *), void *data);
SEXP R_tryCatchError(SEXP (*fun)(void *data), void *data,
		     SEXP (*hndlr)(SEXP cond, void *hdata), void *hdata);

SEXP R_UnwindProtect(SEXP (*fun)(void *data), void *data,
                     void (*clean)(void *data, Rboolean jump), void *cdata,
                     SEXP cont);

SEXP Rf_findFun(SEXP sym, SEXP env);
// SEXP Rf_findFun3(SEXP, SEXP, SEXP);

Rboolean R_existsVarInFrame(SEXP env, SEXP name);
SEXP R_getVar(SEXP sym, SEXP env, Rboolean inherits);

R_xlen_t Rf_xlength(SEXP);

SEXP R_lsInternal3(SEXP, Rboolean, Rboolean);

SEXP Rf_duplicate(SEXP s);

SEXP Rf_defineVar(SEXP sym, SEXP s, SEXP env);

/* src/include/Rinlinedfunc.h */
SEXP Rf_protect(SEXP s);
void Rf_unprotect(int n);
void Rf_unprotect_ptr(SEXP s);

void R_PreserveObject(SEXP s);
void R_ReleaseObject(SEXP s);

extern SEXP R_NaString; /* a CHARSXP */
extern SEXP R_BlankString;
extern SEXP R_BlankScalarString;

extern SEXP R_GlobalEnv;

extern SEXP R_EmptyEnv;

Rboolean R_EnvironmentIsLocked(SEXP env);

extern SEXP R_BaseEnv;
extern SEXP R_BaseNamespace;

extern SEXP R_NilValue;
extern SEXP R_UnboundValue;
extern SEXP R_MissingArg;

Rboolean (Rf_isNull)(SEXP s);
Rboolean (Rf_isList)(SEXP s);
Rboolean Rf_isS4(SEXP s);

SEXP Rf_install(const char *);
SEXP Rf_installChar(SEXP x);
SEXP Rf_mkChar(const char *);
SEXP Rf_mkString(const char *);

typedef enum {
  CE_NATIVE = 0,
  CE_UTF8   = 1,
  CE_LATIN1 = 2,
  CE_BYTES  = 3,
  CE_SYMBOL = 5,
  CE_ANY    = 99
} cetype_t;

cetype_t Rf_getCharCE(SEXP);
Rboolean Rf_charIsASCII(SEXP);
Rboolean Rf_charIsUTF8(SEXP);
Rboolean Rf_charIsLatin1(SEXP);
SEXP Rf_mkCharCE(const char *, cetype_t);
SEXP Rf_mkCharLenCE(const char *, int n, cetype_t encoding);
const char *Rf_reEnc(const char *x, cetype_t ce_in, cetype_t ce_out, int subst);

const char * Rf_translateChar(SEXP);
const char * Rf_translateCharUTF8(SEXP);

typedef enum {
  Bytes = 0,
  Chars = 1,
  Width = 2
} nchar_type;

SEXP (PRINTNAME)(SEXP x);

/* Added in R-4.5.0 */
SEXP R_ParentEnv(SEXP env);
SEXP R_mkClosure(SEXP formals, SEXP body, SEXP env);
SEXP R_ClosureFormals(SEXP env);
SEXP R_ClosureBody(SEXP env);
SEXP R_ClosureEnv(SEXP env);

/* include/Rdefines.h */

extern SEXP R_ClassSymbol;
extern SEXP R_NameSymbol;
extern SEXP R_DimSymbol;

/* include/Rinternals.h */
Rboolean (Rf_isSymbol)(SEXP s);

/* include/R_ext/Parse.h */
typedef enum {
    PARSE_NULL,
    PARSE_OK,
    PARSE_INCOMPLETE,
    PARSE_ERROR,
    PARSE_EOF
} ParseStatus;

SEXP R_ParseVector(SEXP text, int num, ParseStatus *status, SEXP srcfile);

/* include/Defn.h */
extern int R_interrupts_pending;

/* include/Rinterface.h */
extern Rboolean R_Interactive ;
extern void* R_GlobalContext;
extern int R_SignalHandlers;
extern uintptr_t R_CStackLimit;
extern uintptr_t R_CStackStart;

typedef enum {
    SA_NORESTORE,/* = 0 */
    SA_RESTORE,
    SA_DEFAULT,/* was === SA_RESTORE */
    SA_NOSAVE,
    SA_SAVE,
    SA_SAVEASK,
    SA_SUICIDE
} SA_TYPE;


#ifdef OSNAME_NT
extern char *getDLLVersion(void);
extern char *getRUser(void);
extern char *get_R_HOME(void);
extern void freeRUser(char *);
extern void free_R_HOME(char *);
extern void setup_term_ui(void);
extern int UserBreak;  /* LibExtern */
extern Rboolean AllDevicesKilled;
/* extern void editorcleanall(void); */
/* extern int GA_initapp(int, char **); */
/* extern void GA_appcleanup(void); */
extern void readconsolecfg(void);

typedef int (*blah1) (const char *, char *, int, int);
typedef void (*blah2) (const char *, int);
typedef void (*blah3) (void);
typedef void (*blah4) (const char *);
/* Return value here is expected to be 1 for Yes, -1 for No and 
 * 0 for Cancel: symbolic constants in graphapp.h */
typedef int (*blah5) (const char *);
typedef void (*blah6) (int);
typedef void (*blah7) (const char *, int, int);
typedef enum {RGui, RTerm, LinkDLL} UImode;
#else  /* OSNAME_NT */
#endif  /* OSNAME_NT */

/* preprocess-define-begin */
#define R_SIZE_T size_t
/* preprocess-define-end */

typedef struct
{
  Rboolean R_Quiet;
  Rboolean R_Slave;
  Rboolean R_Interactive;
  Rboolean R_Verbose;
  Rboolean LoadSiteFile;
  Rboolean LoadInitFile;
  Rboolean DebugInitFile;
  SA_TYPE RestoreAction;
  SA_TYPE SaveAction;
  R_SIZE_T vsize;
  R_SIZE_T nsize;
  R_SIZE_T max_vsize;
  R_SIZE_T max_nsize;
  R_SIZE_T ppsize;
  int NoRenviron;
  
#ifdef OSNAME_NT
  char *rhome;               /* R_HOME */
  char *home;                /* HOME  */
  blah1 ReadConsole;
  blah2 WriteConsole;
  blah3 CallBack;
  blah4 ShowMessage;
  blah5 YesNoCancel;
  blah6 Busy;
  UImode CharacterMode;
  blah7 WriteConsoleEx; /* used only if WriteConsole is NULL */
#else  /* OSNAME_NT */
#endif  /* OSNAME_NT */
} structRstart;

typedef structRstart *Rstart;

void R_DefParams(Rstart rs);
void R_SetParams(Rstart rs);

/*
void R_SizeFromEnv(Rstart rs);
void R_common_command_line(int *n, char **argv, Rstart rs);
*/

void R_set_command_line_arguments(int argc, char **argv);

void setup_Rmainloop(void);
void run_Rmainloop(void);
void Rf_mainloop(void);

extern FILE *R_Consolefile;
extern FILE *R_Outputfile;

#ifdef R_INTERFACE_PTRS
extern void (*ptr_R_Suicide)(const char *);
extern void (*ptr_R_ShowMessage)(const char *);
extern int  (*ptr_R_ReadConsole)(const char *, unsigned char *, int, int);
extern void (*ptr_R_WriteConsole)(const char *, int);
extern void (*ptr_R_WriteConsoleEx)(const char *, int, int);
extern void (*ptr_R_ResetConsole)(void);
extern void (*ptr_R_FlushConsole)(void);
extern void (*ptr_R_ClearerrConsole)(void);
extern void (*ptr_R_Busy)(int);
extern void (*ptr_R_CleanUp)(SA_TYPE, int, int);
extern int  (*ptr_R_ShowFiles)(int, const char **, const char **,
                               const char *, Rboolean, const char *);
extern int  (*ptr_R_ChooseFile)(int, char *, int);
extern int  (*ptr_R_EditFile)(const char *);
extern void (*ptr_R_loadhistory)(SEXP, SEXP, SEXP, SEXP);
extern void (*ptr_R_savehistory)(SEXP, SEXP, SEXP, SEXP);
extern void (*ptr_R_addhistory)(SEXP, SEXP, SEXP, SEXP);

// added in 3.0.0
extern int  (*ptr_R_EditFiles)(int, const char **,
                               const char **, const char *);
// naming follows earlier versions in R.app
extern SEXP (*ptr_do_selectlist)(SEXP, SEXP, SEXP, SEXP);
extern SEXP (*ptr_do_dataentry)(SEXP, SEXP, SEXP, SEXP);
extern SEXP (*ptr_do_dataviewer)(SEXP, SEXP, SEXP, SEXP);
extern void (*ptr_R_ProcessEvents)(void);
#endif  /* R_INTERFACE_PTRS */

typedef unsigned int R_NativePrimitiveArgType;

typedef struct {
    const char *name;
    DL_FUNC     fun;
    int         numArgs;
    R_NativePrimitiveArgType *types;
} R_CMethodDef;

typedef R_CMethodDef R_FortranMethodDef;


typedef struct {
    const char *name;
    DL_FUNC     fun;
    int         numArgs;
} R_CallMethodDef;

typedef R_CallMethodDef R_ExternalMethodDef;

typedef struct _DllInfo DllInfo;

int R_registerRoutines(DllInfo *info,
                       const R_CMethodDef * const croutines,
                       const R_CallMethodDef * const callRoutines,
                       const R_FortranMethodDef * const fortranRoutines,
                       const R_ExternalMethodDef * const externalRoutines);

DllInfo *R_getEmbeddingDllInfo(void);

/* External pointer interface */
SEXP R_MakeExternalPtr(void *p, SEXP tag, SEXP prot);
void *R_ExternalPtrAddr(SEXP s);
SEXP R_ExternalPtrTag(SEXP s);
SEXP R_ExternalPtrProtected(SEXP s);
void R_ClearExternalPtr(SEXP s);
void R_SetExternalPtrAddr(SEXP s, void *p);
void R_SetExternalPtrTag(SEXP s, SEXP tag);
void R_SetExternalPtrProtected(SEXP s, SEXP p);
/* Added in R 3.4.0 */
SEXP R_MakeExternalPtrFn(DL_FUNC p, SEXP tag, SEXP prot);
DL_FUNC R_ExternalPtrAddrFn(SEXP s);
