/* Original cases for the benchmark. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "cJSON.h"
#include "cJSON_Utils.h"
static void show(const char *name, cJSON *j) { char *a = cJSON_PrintUnformatted(j), *b = cJSON_Print(j); printf("%s %s %lu\n", name, a ? a : "(none)", b ? (unsigned long)strlen(b) : 0ul); free(a); free(b); }
static void read_one(const char *text) { const char *end = NULL; cJSON *j = cJSON_ParseWithOpts(text, &end, 1); if (!j) printf("bad at %ld of %s\n", cJSON_GetErrorPtr() ? (long)(cJSON_GetErrorPtr() - text) : -1l, text); else show("ok", j); cJSON_Delete(j); }
int main(void) {
  static const char *const texts[] = {"{\"a\":[1,2.5,-3e10,0.1,1e-7],\"b\":{\"c\":null,\"d\":true,\"e\":false}}", "\"\\u00e4\\u20ac\\ud83d\\ude00\\n\\t\\\"\\\\\\/\"", "\"\\ud83d\"", "\"\\u12g4\"", "[1,2", "{\"a\" 1}", "[]", "{}", " \n[ [ [ ] ] ] ", "tru", "1 2", "\"open", "[1,]", "123456789012", "0.30000000000000004", "\xEF\xBB\xBF[7]"};
  size_t i; char deep[2100]; cJSON *a, *b, *p, *q, *r;
  int numbers[] = {3, 1, 2}; double reals[] = {0.5, 1.25}; const char *words[] = {"x", "y", "\x01z"};
  printf("%s\n", cJSON_Version());
  for (i = 0; i < sizeof texts / sizeof *texts; i++) read_one(texts[i]);
  memset(deep, '[', 1001); memset(deep + 1001, ']', 1001); deep[2002] = 0; a = cJSON_Parse(deep); printf("deep %d\n", a != NULL); cJSON_Delete(a);
  a = cJSON_CreateObject(); cJSON_AddItemToObject(a, "n", cJSON_CreateIntArray(numbers, 3)); cJSON_AddItemToObject(a, "r", cJSON_CreateDoubleArray(reals, 2)); cJSON_AddItemToObject(a, "w", cJSON_CreateStringArray(words, 3));
  cJSON_AddNumberToObject(a, "Zed", 9); cJSON_AddStringToObject(a, "s", "text"); cJSON_AddRawToObject(a, "raw", "[0]"); cJSON_AddTrueToObject(a, "t"); cJSON_AddNullToObject(a, "nul"); show("made", a);
  printf("%d %d %s %g\n", cJSON_GetArraySize(cJSON_GetObjectItem(a, "N")), cJSON_HasObjectItem(a, "none"), cJSON_GetStringValue(cJSON_GetObjectItemCaseSensitive(a, "s")), cJSON_GetNumberValue(cJSON_GetArrayItem(cJSON_GetObjectItem(a, "n"), 0)));
  b = cJSON_Duplicate(a, 1); printf("same %d\n", cJSON_Compare(a, b, 1)); cJSON_ReplaceItemInObject(b, "s", cJSON_CreateString("other")); cJSON_DeleteItemFromObject(b, "t"); cJSON_InsertItemInArray(cJSON_GetObjectItem(b, "n"), 1, cJSON_CreateNumber(8)); cJSON_DeleteItemFromArray(cJSON_GetObjectItem(b, "w"), 0); printf("same %d\n", cJSON_Compare(a, b, 1)); show("changed", b);
  p = cJSONUtils_GeneratePatches(a, b); show("patch", p); q = cJSON_Duplicate(a, 1); printf("apply %d", cJSONUtils_ApplyPatches(q, p)); printf(" same %d\n", cJSON_Compare(q, b, 1)); r = cJSONUtils_GenerateMergePatch(a, b); show("merge", r); q = cJSONUtils_MergePatch(q, r); show("merged", q); cJSON_Delete(r);
  r = cJSON_Parse("[{\"op\":\"test\",\"path\":\"/n/0\",\"value\":4}]"); printf("refused %d\n", cJSONUtils_ApplyPatches(a, r)); cJSON_Delete(r);
  r = cJSON_Parse("[{\"op\":\"move\",\"from\":\"/n/0\",\"path\":\"/r/0\"},{\"op\":\"copy\",\"from\":\"/s\",\"path\":\"/w/-\"},{\"op\":\"replace\",\"path\":\"/Zed\",\"value\":[1]},{\"op\":\"remove\",\"path\":\"/raw\"}]"); printf("moved %d\n", cJSONUtils_ApplyPatches(a, r)); show("moved", a); cJSON_Delete(r);
  printf("%s\n", cJSONUtils_GetPointer(a, "/w/2") ? cJSONUtils_GetPointer(a, "/w/2")->valuestring : "(none)"); { char *s = cJSONUtils_FindPointerFromObjectTo(a, cJSON_GetArrayItem(cJSON_GetObjectItem(a, "w"), 1)); printf("%s\n", s ? s : "(none)"); free(s); } cJSONUtils_SortObject(a); show("sorted", a);
  { char text[] = "{ /* c */ \"a\" : \"b // no\", // x\n \"d\" : 1 }", small[8]; cJSON_Minify(text); printf("%s\n", text); printf("room %d\n", cJSON_PrintPreallocated(a, small, sizeof small, 0)); }
  cJSON_Delete(a); cJSON_Delete(b); cJSON_Delete(p); cJSON_Delete(q); return 0;
}
